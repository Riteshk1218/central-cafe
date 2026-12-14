"""Cafe-side subscription screens: current plan, plans list, submit manual payment, invoices."""
from django.db import IntegrityError, transaction
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.core.exceptions import Conflict
from apps.core.tenancy import CafeContextMixin
from apps.core.utils import audit

from .features import FEATURES
from .models import Invoice, PaymentProof, PaymentTransaction, PlatformSettings, SubscriptionHistory, SubscriptionPlan
from .serializers import (HistorySerializer, InvoiceSerializer, PaymentRequestSerializer, PaymentSerializer,
                          PlanSerializer)
from .services import expected_amount, get_entitlements, subscription_state


class SubscriptionOverviewView(CafeContextMixin, APIView):
    permission_map = {"read": "subscription.manage"}
    allow_when_suspended = True

    def get(self, request):
        cafe = request.cafe
        state = subscription_state(cafe)
        ps = PlatformSettings.load()
        from apps.floor.models import DiningArea, RestaurantTable
        from apps.menu.models import MenuProduct
        from apps.offers.models import PromotionalOffer
        from apps.tenants.models import CafeMembership

        usage = {
            "max_dining_areas": DiningArea.objects.filter(cafe=cafe).count(),
            "max_tables": RestaurantTable.objects.filter(cafe=cafe).count(),
            "max_products": MenuProduct.objects.filter(cafe=cafe).count(),
            "max_employees": CafeMembership.objects.filter(cafe=cafe, is_owner=False, is_active=True).count(),
            "max_offers": PromotionalOffer.objects.filter(cafe=cafe, is_active=True).count(),
        }
        return Response({
            "state": {"status": state.status, "plan": PlanSerializer(state.plan).data if state.plan else None,
                      "end_date": state.end_date, "days_left": state.days_left, "grace_until": state.grace_until},
            "entitlements": get_entitlements(cafe),
            "usage": usage,
            "features": [{"key": k, "label": label, "type": t, "description": d} for k, label, t, d in FEATURES],
            "plans": PlanSerializer(SubscriptionPlan.objects.filter(is_active=True, is_public=True), many=True).data,
            "payment_instructions": {"upi_id": ps.upi_id, "bank_details": ps.bank_details, "support_email": ps.support_email},
            "history": HistorySerializer(SubscriptionHistory.objects.filter(cafe=cafe)[:30], many=True).data,
            "payments": PaymentSerializer(PaymentTransaction.objects.filter(cafe=cafe).select_related("plan", "invoice")
                                          .prefetch_related("proofs")[:30], many=True).data,
            "invoices": InvoiceSerializer(Invoice.objects.filter(cafe=cafe).select_related("plan", "payment")[:30], many=True).data,
        })


class PaymentRequestView(CafeContextMixin, APIView):
    """Owner submits a manual payment. It stays 'pending' until a super admin verifies it."""

    permission_map = {"write": "subscription.manage"}
    allow_when_suspended = True
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "public_request"

    def post(self, request):
        s = PaymentRequestSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        cafe = request.cafe
        if PaymentTransaction.objects.filter(cafe=cafe, status="pending").count() >= 3:
            raise Conflict("You already have pending payment requests. Please wait for verification.")
        try:
            with transaction.atomic():
                p = PaymentTransaction.objects.create(
                    cafe=cafe, plan=d["plan"], billing_cycle=d["billing_cycle"], months=d["months"], amount=d["amount"],
                    expected_amount=expected_amount(d["plan"], d["billing_cycle"], d["months"]), method=d["method"],
                    utr=d.get("utr", ""), payment_date=d["payment_date"], note=d.get("note", ""), submitted_by=request.user)
                if d.get("proof"):
                    proof = PaymentProof(payment=p)
                    proof.file = d["proof"]
                    proof.full_clean(exclude=["payment"])
                    proof.save()
        except IntegrityError:
            raise Conflict("This transaction number was already submitted.")
        audit(request, "subscription.payment_submitted", "payment", p.pk, f"{p.amount} via {p.method}")
        from apps.notifications.services import notify_platform_admins

        notify_platform_admins("payment_submitted", f"Payment to verify: {cafe.name}",
                               f"{cafe.name} submitted Rs {p.amount} ({p.get_method_display()}, UTR {p.utr or '-'}) for {p.plan.name}.",
                               cafe=cafe, link="/admin/payments")
        return Response(PaymentSerializer(p).data, status=201)


class InvoiceDetailView(CafeContextMixin, APIView):
    permission_map = {"read": "subscription.manage"}
    allow_when_suspended = True

    def get(self, request, pk):
        inv = Invoice.objects.filter(cafe=request.cafe, pk=pk).select_related("plan", "payment").first()
        if inv is None:
            from rest_framework.exceptions import NotFound

            raise NotFound()
        return Response(InvoiceSerializer(inv).data)


def proof_response(proof):
    import mimetypes
    import os

    from django.http import FileResponse

    name = os.path.basename(proof.file.name)
    ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
    resp = FileResponse(proof.file.open("rb"), content_type=ctype)
    resp["Content-Disposition"] = f'inline; filename="{name}"'
    resp["X-Content-Type-Options"] = "nosniff"
    return resp


class CafeProofDownloadView(CafeContextMixin, APIView):
    permission_map = {"read": "subscription.manage"}
    allow_when_suspended = True

    def get(self, request, pk):
        proof = PaymentProof.objects.filter(pk=pk, payment__cafe=request.cafe).first()
        if proof is None:
            from rest_framework.exceptions import NotFound

            raise NotFound()
        return proof_response(proof)
