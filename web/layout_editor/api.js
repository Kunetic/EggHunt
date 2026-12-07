// Talks to the editor server.
// The server owns the layout: every call returns the full current layout,
// plus whether undo and redo are possible.

// Fetch the current layout and undo/redo state.
export async function fetchState() {
  const response = await fetch("/api/layout");

  return response.json();
}

// Fetch editor settings, such as where Studio's 3D view runs.
export async function fetchConfig() {
  const response = await fetch("/api/config");

  return response.json();
}

// Ask the server to perform an action, such as "add_wall" or "undo".
// A refused action throws an error that carries the server's unchanged state.
export async function sendAction(action, params = {}) {
  const response = await fetch(`/api/${action}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
  });
  const body = await response.json();

  if (!response.ok) {
    const error = new Error(body.error);
    error.state = body;
    throw error;
  }

  return body;
}
