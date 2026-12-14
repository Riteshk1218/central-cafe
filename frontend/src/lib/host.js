// Detect if the app is opened on a cafe's subdomain (e.g. urban-brew.localhost:5173 or urban-brew.centralcafe.in).
const PLATFORM_HOSTS = (import.meta.env.VITE_PLATFORM_HOSTS || 'localhost,127.0.0.1,www,app').split(',')

const SHARED_HOST_SUFFIXES = (import.meta.env.VITE_SHARED_HOST_SUFFIXES || '.onrender.com,.vercel.app,.netlify.app').split(',')

export function storefrontSlugFromHost() {
  const host = window.location.hostname.toLowerCase()
  if (/^\d+\.\d+\.\d+\.\d+$/.test(host)) return null
  // Shared hosting domains (e.g. central-cafe.onrender.com) are the platform itself, not a cafe subdomain.
  // There the customer websites open at /site/<slug>.
  if (SHARED_HOST_SUFFIXES.some((s) => host.endsWith(s))) return null
  const parts = host.split('.')
  if (parts.length >= 2 && !PLATFORM_HOSTS.includes(parts[0])) {
    // sub.localhost (dev) or sub.domain.tld (prod)
    if (parts[parts.length - 1] === 'localhost' || parts.length >= 3) return parts[0]
  }
  return null
}

export function storefrontUrl(slug) {
  const host = window.location.hostname.toLowerCase()
  if (!import.meta.env.VITE_STOREFRONT_URL && SHARED_HOST_SUFFIXES.some((s) => host.endsWith(s))) {
    return `${window.location.origin}/site/${slug}`
  }
  const tpl = import.meta.env.VITE_STOREFRONT_URL || `${window.location.protocol}//{slug}.localhost:${window.location.port || 80}`
  return tpl.replace('{slug}', slug)
}
