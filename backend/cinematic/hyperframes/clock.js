const composition = document.querySelector("[data-composition-id='film']");
const duration = Number(composition.dataset.duration);
let drawFrame;
let currentTime = 0;

window.filmClock = {
  attach(draw) {
    drawFrame = draw;
    drawFrame(currentTime);
  },
};

// A property setter runs even during a seek that suppresses timeline callbacks.
const frameClock = {
  get time() { return currentTime; },
  set time(value) {
    currentTime = value;
    drawFrame?.(value);
  },
};

const timeline = gsap.timeline({paused: true});
timeline.to(frameClock, {time: duration, duration, ease: "none"}, 0);
window.__timelines = window.__timelines || {};
window.__timelines.film = timeline;
