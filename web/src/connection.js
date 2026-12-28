const RETRY_DELAY = 2000;

/**
 * Connection to the Python server, opened again by itself.
 * The map is read again each time: the server may have been restarted with another city.
 * handlers: onCity(city, scenarios), onFrame(frame), onMessage(text), onConnected(true or false).
 */
export function connect(handlers) {
  let socket, timer, closed = false;

  async function open() {
    try {
      const [city, scenarios] = await Promise.all(["/api/map", "/api/scenarios"].map(async url => {
        const response = await fetch(url);
        if (!response.ok) throw new Error(`${url}: ${response.status}`);
        return response.json();
      }));
      if (closed) return;
      handlers.onCity(city, scenarios);
      socket = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws?client=react`);
      socket.onopen = () => handlers.onConnected(true);
      socket.onmessage = event => {
        const message = JSON.parse(event.data);
        if (message.type === "message") handlers.onMessage(message.text);
        else if (message.type === "frame") handlers.onFrame(message);
      };
      socket.onclose = retry;
    } catch {
      retry();
    }
  }

  function retry() {
    if (closed) return;
    handlers.onConnected(false);
    timer = setTimeout(open, RETRY_DELAY);
  }

  open();
  return {
    /** False when disconnected: a command is never kept for later. */
    send(command) {
      if (socket?.readyState !== WebSocket.OPEN) return false;
      socket.send(JSON.stringify(command));
      return true;
    },
    close() {
      closed = true;
      clearTimeout(timer);
      socket?.close();
    },
  };
}
