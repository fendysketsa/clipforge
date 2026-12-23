import { isProceduralStoryPreview } from "./storyInput";
import type { StoryboardPreview } from "../types/clip.type";

const compactStoryboardField = (value: string, maximum: number) => value
  .replace(/^\s*#{1,6}\s*ADEGAN\b.*$/gim, "")
  .replace(/^\s*(?:VISUAL|NARASI|ARAHAN SUTRADARA|PROPERTI ADEGAN|TEKS LAYAR)\s*:/gim, "")
  .replace(/\s+/g, " ")
  .trim()
  .slice(0, maximum);

const compactDialogueTurns = (scene: StoryboardPreview["scenes"][number]) => scene.dialogue_turns
  .map((turn) => ({
    speaker: compactStoryboardField(turn.speaker, 48),
    gender: turn.gender,
    text: compactStoryboardField(turn.text, 900),
    ...(turn.register ? { register: turn.register } : {}),
    ...(turn.delivery ? { delivery: turn.delivery } : {}),
    ...(turn.shot ? { shot: turn.shot } : {}),
    ...(typeof turn.pause_ms === "number" ? { pause_ms: turn.pause_ms } : {}),
    ...(turn.spoken_text?.trim() ? { spoken_text: compactStoryboardField(turn.spoken_text, 900) } : {}),
  }))
  .filter((turn) => turn.speaker && turn.text)
  .slice(0, 24);

export const serializeStoryboard = (storyboard: StoryboardPreview) => {
  const procedural = isProceduralStoryPreview(storyboard.animation_mode);
  const blocks = [
    ...(storyboard.animation_mode === "local_procedural_2d_article" ? ["/film-artikel"] : []),
    ...(["local_procedural_2d_horror", "local_horror_2d_cinema"].includes(storyboard.animation_mode) ? ["PROFIL PRODUKSI: horor_sinematik_lokal_v1"] : []),
    `JUDUL: ${compactStoryboardField(storyboard.title, 100)}`,
    `GAYA VISUAL: ${compactStoryboardField(storyboard.art_bible, 600)}`,
    `KARAKTER KONSISTEN: ${compactStoryboardField(storyboard.character_bible, 900)}`,
    `LOKASI KONSISTEN: ${compactStoryboardField(storyboard.location_bible, 700)}`,
    `SUTRADARA: ${compactStoryboardField(storyboard.director_bible, 900)}`,
    `PROPERTI KONSISTEN: ${compactStoryboardField(storyboard.property_bible, 1000)}`,
  ];
  storyboard.scenes.forEach((scene, position) => {
    const camera = compactStoryboardField(scene.camera_motion, 80);
    const direction = compactStoryboardField(scene.director_direction, 900);
    const filmDirection = `move=${camera || "push_in"}; ${direction.replace(/(^|;)\s*move\s*=[^;]*;?/gi, "$1").trim()}`;
    blocks.push([
      `### ADEGAN ${position + 1} — ${compactStoryboardField(scene.title, 64) || `Bagian ${position + 1}`}`,
      `VISUAL: ${compactStoryboardField(scene.visual_prompt, 900)}`,
      `ARAHAN SUTRADARA: ${procedural ? filmDirection : [camera ? `Gerak kamera ${camera}.` : "", direction].filter(Boolean).join(" ")}`,
      `PROPERTI ADEGAN: ${compactStoryboardField(scene.property_direction, 1100)}`,
      `NARASI: ${compactStoryboardField(scene.narration, 5000)}`,
      `DIALOG JSON: ${JSON.stringify(compactDialogueTurns(scene))}`,
      ...(procedural ? [] : [`KEYFRAME: ${scene.keyframe_file}`]),
      `TEKS LAYAR: ${compactStoryboardField(scene.on_screen_text, 64)}`,
    ].join("\n"));
  });
  return blocks.join("\n\n").trim();
};
