// Caso: função com corpo e 6 parâmetros reprova no `welt/max-params`.
export function area(
  left: number,
  top: number,
  right: number,
  bottom: number,
  scale: number,
  offset: number,
): number {
  return (right - left) * (bottom - top) * scale + offset;
}
