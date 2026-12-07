// Reads the text on a prescription photo inside the browser: the photo never leaves the device.
// The OCR engine, its WebAssembly core and the English model are served from our own site (Vite copies
// them from node_modules), so the page's CSP doesn't have to allow a CDN.
import workerPath from 'tesseract.js/dist/worker.min.js?url';
import corePath from 'tesseract.js-core/tesseract-core-simd-lstm.wasm.js?url';
import englishModel from '@tesseract.js-data/eng/4.0.0_best_int/eng.traineddata.gz?url';

const LSTM_ONLY = 1;
// The worker fetches `${langPath}/eng.traineddata.gz`, so the file keeps its name (vite.config.js) and
// langPath is its folder. Passing the bytes as { code, data } fails in tesseract.js 7.0.0: it names the
// language after the data.
const langPath = englishModel.slice(0, englishModel.lastIndexOf('/'));

// onProgress gets 0–1 while the text is read.
export async function readPrescription(image, onProgress) {
  const { createWorker } = await import('tesseract.js'); // loaded on first use, not with the page
  const worker = await createWorker('eng', LSTM_ONLY, {
    langPath,
    workerPath,
    corePath, // shortcut: SIMD build only (every current browser has it); add the plain core for older ones
    workerBlobURL: false, // a same-origin worker file, which the CSP allows; a blob: worker it would not
    logger: (message) => {
      if (message.status === 'recognizing text') onProgress(message.progress);
    },
  });
  try {
    const { data } = await worker.recognize(image);
    return data.text;
  } finally {
    await worker.terminate();
  }
}
