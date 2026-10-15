// --- Audio Feedback (Consolidated Web Audio API Synthesizer) ---
(function () {
  function updateVolumeUI() {
    if (!window.audioService) return;
    const currentVolume = window.audioService.getVolume();
    const soundEnabled = !window.audioService.isMuted() && currentVolume > 0;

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
      if (!window.audioService) return;
      window.audioService.getAudioContext();
      const isMuted = window.audioService.isMuted();
      const currentVol = window.audioService.getVolume();
      if (!isMuted && currentVol > 0) {
        window.audioService.setMuted(true);
      } else {
        window.audioService.setMuted(false);
        if (currentVol <= 0) window.audioService.setVolume(0.8);
      }
      updateVolumeUI();
    });
  }

  if (arenaVolSlider) {
    arenaVolSlider.addEventListener('input', (e) => {
      if (!window.audioService) return;
      window.audioService.getAudioContext();
      const val = parseInt(e.target.value, 10);
      const newVol = Math.max(0, Math.min(100, val)) / 100;
      window.audioService.setVolume(newVol);
      updateVolumeUI();
    });
  }

  if (window.bus) {
    window.bus.on('audio:volume-change', updateVolumeUI);
  }

  // Initialize UI on load
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', updateVolumeUI);
  } else {
    updateVolumeUI();
  }
})();