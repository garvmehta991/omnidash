/**
 * OmniDash Consolidated Web Audio Synthesizer Service.
 * Single unified AudioContext, persisted volume/mute state, and shared chimes.
 */

(function () {
  let audioCtx = null;
  let volume = 0.8;
  let muted = false;

  // Initialize from storage if available
  if (window.storage) {
    const savedVol = window.storage.get('audio_volume', 0.8);
    const savedMuted = window.storage.get('audio_muted', false);
    volume = typeof savedVol === 'number' ? Math.max(0, Math.min(1, savedVol)) : 0.8;
    muted = !!savedMuted;
  }

  function getAudioContext() {
    if (!audioCtx) {
      const AudioCtxClass = window.AudioContext || window.webkitAudioContext;
      if (AudioCtxClass) {
        audioCtx = new AudioCtxClass();
      }
    }
    if (audioCtx && audioCtx.state === 'suspended') {
      audioCtx.resume();
    }
    return audioCtx;
  }

  function playBeep(freq, duration = 0.15, type = 'sine', baseVol = 0.15) {
    if (muted || volume <= 0) return;
    try {
      const ctx = getAudioContext();
      if (!ctx) return;

      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      const now = ctx.currentTime;

      osc.type = type || 'sine';
      osc.frequency.setValueAtTime(freq, now);

      const effVol = (baseVol || 0.15) * volume;
      gain.gain.setValueAtTime(0.0001, now);
      gain.gain.linearRampToValueAtTime(effVol, now + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.00001, now + duration);

      osc.connect(gain);
      gain.connect(ctx.destination);

      osc.start(now);
      osc.stop(now + duration);
    } catch (e) {
      // Audio autoplay policy or hardware error
    }
  }

  function playAlertChime() {
    if (muted || volume <= 0) return;
    try {
      playBeep(523.25, 0.15, 'sine', 0.15); // C5
      setTimeout(() => playBeep(659.25, 0.18, 'sine', 0.15), 160); // E5
      setTimeout(() => playBeep(783.99, 0.25, 'triangle', 0.2), 340); // G5
    } catch (e) {}
  }

  function setVolume(val) {
    volume = Math.max(0, Math.min(1, parseFloat(val) || 0));
    if (volume > 0) muted = false;
    if (window.storage) {
      window.storage.set('audio_volume', volume);
      window.storage.set('audio_muted', muted);
    }
    if (window.bus) {
      window.bus.emit('audio:volume-change', { volume, muted });
    }
  }

  function setMuted(val) {
    muted = !!val;
    if (window.storage) {
      window.storage.set('audio_muted', muted);
    }
    if (window.bus) {
      window.bus.emit('audio:volume-change', { volume, muted });
    }
  }

  function getVolume() {
    return volume;
  }

  function isMuted() {
    return muted;
  }

  const audioService = {
    getAudioContext,
    playBeep,
    playAlertChime,
    setVolume,
    getVolume,
    setMuted,
    isMuted,
  };

  window.audioService = audioService;
  window.playBeep = playBeep;
  window.playAlertChime = playAlertChime;
})();
