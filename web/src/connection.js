const RETRY_DELAY = 2000;

/** What the browser asks to the simulator: no vehicle nor road, since this page has no map. */
export const socketAddress = simulator => `${simulator.replace(/^http/, "ws")}/ws?client=react&view=summary`;

/**
 * Connection to the simulator, opened again by itself.
 * handlers: onScenarios(list), onFrame(frame), onMessage(text), onConnected(true or false).
 */
export function connect(simulator, handlers) {
  let socket, timer, closed = false;

  // Read again at each connection: a file may have been added. The figures do not wait for this list, and a busy
  // simulator may be too slow to give it: ask until it does.
  async function readScenarios(from) {
    while (!closed && from === socket && from.readyState === WebSocket.OPEN) {
      try {
        const response = await fetch("/api/scenarios");
        if (response.ok) return closed || handlers.onScenarios(await response.json());
      } catch { /* same as a refusal */ }
      await new Promise(resolve => setTimeout(resolve, RETRY_DELAY));
    }
  }

  function open() {
    socket = new WebSocket(socketAddress(simulator));
    socket.onopen = () => {
      handlers.onConnected(true);
      readScenarios(socket);
    };
    socket.onmessage = event => {
      const message = JSON.parse(event.data);
      if (message.type === "message") handlers.onMessage(message.text);
      else if (message.type === "frame") handlers.onFrame(message);
    };
    socket.onclose = retry;          // also called when the simulator is not there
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
