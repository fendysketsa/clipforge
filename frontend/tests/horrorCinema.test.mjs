import assert from 'node:assert/strict';
import test from 'node:test';
import {prepareStoryInput,isHorrorCinemaPrompt,promptDurationSeconds} from '../lib/storyInput.ts';

test('horror mode preserves the original premise and sets a ten-minute local 3D request',()=>{
  const value=prepareStoryInput('Radio Terakhir. Saka mencari sumber suara.','horror');
  assert.equal(isHorrorCinemaPrompt(value),true);
  assert.equal(promptDurationSeconds(value,180),600);
  assert.match(value,/2D.*16:9.*lokal/);
  assert.match(value,/Saka mencari sumber suara/);
});
test('editing or restoring a directed horror storyboard does not lose its motion route',()=>{
  const script='### ADEGAN 1 — Pintu\nNARASI: Mira mematikan radio.';
  assert.equal(isHorrorCinemaPrompt(prepareStoryInput(script,'horror')),true);
  const saved='PROFIL PRODUKSI: horor_sinematik_lokal_v1\n'+script;
  assert.equal(prepareStoryInput(saved,'article'),saved);
  assert.equal(isHorrorCinemaPrompt(saved),true);
});
test('ordinary stories and presenter commands keep their established routes',()=>{
  assert.equal(isHorrorCinemaPrompt('Cerita tentang sutradara horor.'),false);
  assert.equal(prepareStoryInput('Cerita biasa','story'),'Cerita biasa');
  assert.equal(prepareStoryInput('/hypit presenter\nArtikel lama','horror'),'/hypit presenter\nArtikel lama');
});
