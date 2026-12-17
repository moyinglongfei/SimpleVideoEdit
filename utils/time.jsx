var TIME_TICKS_PER_SECOND = __TICKS_PER_SECOND__;

function secondsToTicks(seconds) {
    return seconds * TIME_TICKS_PER_SECOND;
}

function ticksToSeconds(ticks) {
    return ticks / TIME_TICKS_PER_SECOND;
}

function rateFromTicks(ticks) {
    return TIME_TICKS_PER_SECOND / ticks;
}

function nearestFrameIndex(time, frameDuration) {
    return Math.round(time / frameDuration);
}

function snapToNearestFrame(time, frameDuration) {
    return nearestFrameIndex(time, frameDuration) * frameDuration;
}

function snapToPreviousFrame(time, frameDuration) {
    return Math.floor(time / frameDuration) * frameDuration;
}

function snapToNextFrame(time, frameDuration) {
    return Math.ceil(time / frameDuration) * frameDuration;
}

function premiereTimeFromTicks(ticks) {
    var time = new Time();
    time.ticks = String(ticks);
    return time;
}

function premiereFrameCountTimecode(frames, frameTicks) {
    var fps = Math.round(rateFromTicks(frameTicks));
    var seconds = Math.floor(frames / fps);
    function pad(n) { return n < 10 ? "0" + n : String(n); }
    return pad(Math.floor(seconds / 3600)) + ":" + pad(Math.floor(seconds / 60) % 60) + ":" +
        pad(seconds % 60) + ":" + pad(frames % fps);
}

function aeCoveringFrame(seconds, duration, frameDuration) {
    // 容忍 AE 浮点秒数在整帧边界产生的误差。
    var number = Math.min(Math.ceil(duration / frameDuration - 1e-7) - 1, Math.floor(seconds / frameDuration + 1e-7));
    return {frame_number: number, time_seconds: number * frameDuration};
}
