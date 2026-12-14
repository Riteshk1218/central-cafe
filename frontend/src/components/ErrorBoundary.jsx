import { Component } from 'react'

// Shows a friendly message instead of a blank screen if a page crashes while rendering.
export default class ErrorBoundary extends Component {
  constructor(props) { super(props); this.state = { error: null } }
  static getDerivedStateFromError(error) { return { error } }
  componentDidCatch(error, info) { console.error('Page error', error, info) }
  render() {
    if (!this.state.error) return this.props.children
    return (
      <div className="min-h-[50vh] grid place-items-center p-6 text-center">
        <div>
          <h1 className="text-xl font-semibold mb-2">Something went wrong on this page</h1>
          <p className="text-slate-600 mb-4">Your data is safe. Reload the page to try again.</p>
          <button className="rounded-lg bg-brand-700 text-white px-4 h-10" onClick={() => window.location.reload()}>Reload</button>
        </div>
      </div>
    )
  }
}
