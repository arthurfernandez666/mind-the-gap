// Enregistrement au micro (MediaRecorder) : AAC sur iPhone / Safari, Opus sur Chrome.

const TYPES = [
  ['audio/mp4', '.m4a'],
  ['audio/webm;codecs=opus', '.webm'],
  ['audio/webm', '.webm'],
  ['audio/ogg;codecs=opus', '.ogg'],
];

export function recordingSupported() {
  return Boolean(navigator.mediaDevices?.getUserMedia && window.MediaRecorder);
}

// Contexte audio partagé, débloqué par un geste de l'utilisateur (toucher le micro) : il sert ensuite à
// mesurer le volume des enregistrements lancés tout seuls (mode mains libres), ce que Safari refuse sinon.
let shared = null;
export function unlockAudio() {
  try {
    shared ||= new (window.AudioContext || window.webkitAudioContext)();
    if (shared.state === 'suspended') shared.resume().catch(() => {});
  } catch { shared = null; }
}

// Démarre l'enregistrement. onLevel(0..1) reçoit le volume, pour l'animation.
export async function startRecording({ onLevel } = {}) {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 },
  });
  const [mime, ext] = TYPES.find(([m]) => MediaRecorder.isTypeSupported?.(m)) || ['', '.audio'];
  const recorder = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
  const chunks = [];
  recorder.ondataavailable = e => { if (e.data.size) chunks.push(e.data); };
  recorder.start(1000);

  // Niveau sonore pour l'animation
  let ctx, raf, source;
  const own = !shared;
  try {
    ctx = shared || new (window.AudioContext || window.webkitAudioContext)();
    if (ctx.state === 'suspended') ctx.resume().catch(() => {});
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 512;
    source = ctx.createMediaStreamSource(stream);
    source.connect(analyser);
    const data = new Uint8Array(analyser.fftSize);
    const tick = () => {
      analyser.getByteTimeDomainData(data);
      let sum = 0;
      for (const v of data) sum += ((v - 128) / 128) ** 2;
      onLevel?.(Math.min(1, Math.sqrt(sum / data.length) * 4));
      raf = requestAnimationFrame(tick);
    };
    tick();
  } catch { /* pas d'animation, l'enregistrement continue */ }

  function release() {
    cancelAnimationFrame(raf);
    try { source?.disconnect(); } catch { /* déjà débranché */ }
    if (own) ctx?.close().catch(() => {});
    stream.getTracks().forEach(tr => tr.stop());
  }

  return {
    ext,
    stop: () => new Promise(resolve => {
      recorder.onstop = () => {
        release();
        resolve(new Blob(chunks, { type: recorder.mimeType || mime || 'audio/mp4' }));
      };
      recorder.stop();
    }),
    cancel: () => {
      recorder.onstop = release;
      if (recorder.state !== 'inactive') recorder.stop();
      else release();
    },
  };
}
