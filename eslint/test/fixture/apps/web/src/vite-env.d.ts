// O que o `vite/client` declara para os imports com query que o fixture usa: sem isto o import vira
// `any` e reprova também nas regras `no-unsafe-*`, que não são o assunto do caso.
declare module "*.css?inline" {
  const css: string;
  export default css;
}
