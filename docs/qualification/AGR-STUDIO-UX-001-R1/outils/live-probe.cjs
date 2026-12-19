'use strict';
const os = require('node:os');
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const origin = 'http://127.0.0.1:8003';
const evidence = '.cache/agr-ux-r1/evidence';
const MiB = 1048576;

function assets(folder) {
  const weights = [];
  for (const entry of fs.readdirSync(folder,{withFileTypes:true})) {
    const file = path.join(folder, entry.name);
    if (entry.isDirectory()) weights.push(...assets(file));
    else if (/\.(safetensors|gguf)$/.test(entry.name)) weights.push(fs.statSync(file).size);
  }
  return weights;
}

function infer(body) {
  const payload = JSON.stringify(body);
  return new Promise((resolve, reject) => {
    const request = http.request(origin+'/api/live/query',{
      method:'POST',
      headers:{'Content-Type':'application/json','Content-Length':Buffer.byteLength(payload),Origin:origin},
    },response=>{
      const chunks=[];
      response.on('data',chunk=>chunks.push(chunk));
      response.on('error',reject);
      response.on('end',()=>{
        try {
          resolve({status:response.statusCode, body:JSON.parse(Buffer.concat(chunks).toString('utf8'))});
        } catch(error) { reject(error); }
      });
    });
    request.on('error',reject);
    request.setTimeout(950000,()=>request.destroy(new Error('Le service live n’a pas répondu dans le délai.')));
    request.end(payload);
  });
}

(async()=>{
  const ready=await (await fetch(origin+'/api/live/ready')).json();
  assert.ok(Object.values(ready).every(value=>value===true));
  const status=await (await fetch(origin+'/api/live/status')).json();
  assert.equal(status.busy,false);
  const largest=Math.max(...assets('models'));
  const free=os.freemem();
  const result={
    readiness:ready, totalPhysicalMiB: +(os.totalmem()/MiB).toFixed(1),
    availablePhysicalMiB: +(free/MiB).toFixed(1),
    largestLocalWeightMiB: +(largest/MiB).toFixed(1),
    inference:'NOT_QUALIFIED',
  };
  if (process.argv.includes('--readiness-only')) {
    const previous=JSON.parse(fs.readFileSync(evidence+'/live-attempt.json','utf8').replace(/^\ufeff/,''));
    result.reason='Lors de l’essai réel, le client a dépassé son délai HTTP alors que le processus de recherche restait en cours de démarrage. Le processus de cet essai a été arrêté avant de reprendre la qualification.';
    result.attempt=previous;
  } else if (free < largest) {
    result.reason='La mémoire physique disponible est inférieure au seul plus gros fichier de poids du parcours.';
  } else {
    const started=performance.now();
    try {
      const {status,body}=await infer({
        question:'How do the relationships between the characters influence their decisions in the novel?',
        domain:'novel', max_output_tokens:128,
      });
      result.httpStatus=status;
      fs.writeFileSync(evidence+'/live-response.json',JSON.stringify(body,null,2)+'\n');
      if (status===200 && body.answer && body.sources?.length) result.inference='QUALIFIED';
      else result.reason='Le pipeline réel a renvoyé une erreur ou une réponse incomplète.';
    } catch(error) {
      result.reason='La requête réelle a échoué : '+error.message;
    }
    result.elapsedMs=Math.round(performance.now()-started);
  }
  fs.writeFileSync(evidence+'/live-status.json',JSON.stringify(result,null,2)+'\n');
  console.log(JSON.stringify(result));
})().catch(error=>{console.error(error);process.exitCode=1});
