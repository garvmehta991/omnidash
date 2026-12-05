/**
 * OmniDash High-Precision Background Timer Worker
 * Immune to browser main-thread tab throttling and background suspension.
 * Fires a tick event every 500ms to keep timer perfectly synchronized.
 */
let intervalId = null;

self.onmessage = function (e) {
  const cmd = e.data;
  if (cmd === 'start') {
    if (!intervalId) {
      intervalId = setInterval(function () {
        self.postMessage('tick');
      }, 500);
    }
  } else if (cmd === 'stop') {
    if (intervalId) {
      clearInterval(intervalId);
      intervalId = null;
    }
  }
};
