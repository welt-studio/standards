// Caso: usar o resultado de uma expressão `void` como valor continua reprovando no
// `no-confusing-void-expression`.
export const state = { count: 1 };

function reset(): void {
  state.count = 0;
}

export const result = reset();
