export default function SettingsPage() {
  return (
    <div className="max-w-4xl space-y-6 animate-fade-in">
      <div>
        <h2 className="text-2xl font-bold text-gray-900">Pilot setup</h2>
        <p className="text-sm text-gray-500 mt-1">Current scope and behavior of this working pilot.</p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="card p-5 space-y-3">
          <h3 className="font-semibold text-gray-900">Pilot businesses</h3>
          <div className="flex items-center justify-between border-b border-gray-100 pb-3">
            <div><div className="text-sm font-medium">CEAT</div><div className="text-xs text-gray-500">Consumer and road-safety topics</div></div>
            <span className="status-active">Enabled</span>
          </div>
          <div className="flex items-center justify-between">
            <div><div className="text-sm font-medium">KEC International</div><div className="text-xs text-gray-500">Infrastructure and weather-readiness topics</div></div>
            <span className="status-active">Enabled</span>
          </div>
        </div>

        <div className="card p-5 space-y-3">
          <h3 className="font-semibold text-gray-900">How this pilot runs</h3>
          <ul className="list-disc list-inside text-sm text-gray-600 space-y-2">
            <li>Stories are added by pasting the article text.</li>
            <li>Topic rules select CEAT, KEC, both, or neither.</li>
            <li>Sensitive stories are stopped before drafts are made.</li>
            <li>Drafts expire 48 hours after creation.</li>
            <li>A reviewer decides; nothing is published automatically.</li>
          </ul>
        </div>
      </div>

      <div className="card p-5">
        <h3 className="font-semibold text-gray-900 mb-2">Pilot implementation notes</h3>
        <div className="text-sm text-gray-600 space-y-2">
          <p>Stories, drafts, and decisions are stored in the local SQLite database. This keeps the demo simple and does not require Postgres or Redis.</p>
          <p>Drafts currently use safe, business-specific templates and keyword matching. Live news polling, email notifications, reviewer sign-in, a language model, and Chroma search are not connected in this first working slice.</p>
          <p className="text-xs text-gray-400">For local setup, see <code className="font-mono text-zen-700">app/.env.example</code>. SQLite data is stored in <code className="font-mono text-zen-700">app/brandpulse.db</code>.</p>
        </div>
      </div>
    </div>
  )
}
