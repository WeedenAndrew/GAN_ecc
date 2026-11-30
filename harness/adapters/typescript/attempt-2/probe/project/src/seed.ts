export function seed(value: number): number {
  return value + 1;
}

export function caller(input: number): number {
  return seed(input) * 2;
}
