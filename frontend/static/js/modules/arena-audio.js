// --- Audio Feedback (Web Audio API Synthesizer with YouTube-style volume) ---
    let audioCtx = null;
    let soundEnabled = true;
    let currentVolume = 0.8; // 0.0 to 1.0 (80% default)
    let savedVolume = 0.8;

    function getAudioContext() {
      if (!audioCtx) {
        const AudioContextClass = window.AudioContext || window.webkitAudioContext;
        if (AudioContextClass) audioCtx = new AudioContextClass();
      }
      if (audioCtx && audioCtx.state === 'suspended') {
        audioCtx.resume();
      }
      return audioCtx;
    }

    function playBeep(freq, duration, type, baseVol) {
      if (!soundEnabled || currentVolume <= 0) return;
      try {
        const ctx = getAudioContext();
        if (!ctx) return;
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        const now = ctx.currentTime;

        osc.type = type || 'sine';
        osc.frequency.setValueAtTime(freq, now);

        const effVol = (baseVol || 0.12) * currentVolume;
        gain.gain.setValueAtTime(0.0001, now);
        gain.gain.linearRampToValueAtTime(effVol, now + 0.02);
        gain.gain.exponentialRampToValueAtTime(0.00001, now + duration);

        osc.connect(gain);
        gain.connect(ctx.destination);

        osc.start(now);
        osc.stop(now + duration);
      } catch (e) {}
    }

    function playAlertChime() {
      if (!soundEnabled || currentVolume <= 0) return;
      try {
        playBeep(523.25, 0.15, 'sine', 0.15); // C5
        setTimeout(() => playBeep(659.25, 0.18, 'sine', 0.15), 160); // E5
        setTimeout(() => playBeep(783.99, 0.25, 'triangle', 0.2), 340); // G5
      } catch (e) {}
    }

    function updateVolumeUI() {
      const slider = document.getElementById('arenaVolSlider');
      const pctLabel = document.getElementById('arenaVolPct');
      const iconHigh = document.getElementById('volIconHigh');
      const iconMuted = document.getElementById('volIconMuted');
      const pct = Math.round(currentVolume * 100);

      if (slider) slider.value = pct;
      if (pctLabel) pctLabel.textContent = pct + '%';
      if (iconHigh && iconMuted) {
        if (pct === 0 || !soundEnabled) {
          iconHigh.style.display = 'none';
          iconMuted.style.display = 'block';
        } else {
          iconHigh.style.display = 'block';
          iconMuted.style.display = 'none';
        }
      }
    }

    const soundToggleBtn = document.getElementById('soundToggleBtn');
    const arenaVolSlider = document.getElementById('arenaVolSlider');

    if (soundToggleBtn) {
      soundToggleBtn.addEventListener('click', () => {
        getAudioContext();
        if (currentVolume > 0 && soundEnabled) {
          savedVolume = currentVolume;
          currentVolume = 0;
          soundEnabled = false;
        } else {
          soundEnabled = true;
          currentVolume = savedVolume > 0 ? savedVolume : 0.8;
        }
        updateVolumeUI();
      });
    }

    if (arenaVolSlider) {
      arenaVolSlider.addEventListener('input', (e) => {
        getAudioContext();
        const val = parseInt(e.target.value, 10);
        currentVolume = Math.max(0, Math.min(100, val)) / 100;
        soundEnabled = currentVolume > 0;
        if (soundEnabled) savedVolume = currentVolume;
        updateVolumeUI();
      });
    }