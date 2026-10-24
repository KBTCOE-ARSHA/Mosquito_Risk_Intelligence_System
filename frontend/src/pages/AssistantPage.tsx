// The ARSHA chatbot is served by the backend at /ui on the same origin; it keeps its own
// backend-verified staff login, so the dashboard only hosts it.
export function AssistantPage() {
  return (
    <iframe
      title="ARSHA Assistant"
      src="/ui"
      style={{ width: '100%', height: 'calc(100vh - 140px)', minHeight: 480, border: 0, borderRadius: 12 }}
    />
  );
}
