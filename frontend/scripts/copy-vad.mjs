import {copyFileSync, mkdirSync} from 'node:fs';
import {createRequire} from 'node:module';
import {dirname, join} from 'node:path';
const require=createRequire(import.meta.url);
const target=new URL('../public/vad/',import.meta.url);mkdirSync(target,{recursive:true});
const vad=dirname(require.resolve('@ricky0123/vad-web'));
const ort=dirname(require.resolve('onnxruntime-web/wasm'));
for(const name of ['silero_vad_v5.onnx','vad.worklet.bundle.min.js']) copyFileSync(join(vad,name),new URL(name,target));
for(const name of ['ort-wasm-simd-threaded.wasm','ort-wasm-simd-threaded.mjs']) copyFileSync(join(ort,name),new URL(name,target));
