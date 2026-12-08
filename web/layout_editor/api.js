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

// Fetch the names of the prefabs that objects can be made from.
export async function fetchPrefabs() {
  const response = await fetch("/api/prefabs");

  return (await response.json()).prefabs;
}

// Fetch the names of the layout and task files that can be loaded.
export async function fetchFiles() {
  const response = await fetch("/api/files");

  return response.json();
}

// Fetch how the latest run of a task is doing.
export async function fetchRun() {
  const response = await fetch("/api/run");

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
