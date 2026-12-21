// Callback como `function`: reprova (`prefer-arrow-callback`).
export const doubled = [1, 2].map(function double(value) {
  return value * 2;
});
