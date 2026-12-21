// Ciclo entre pacotes do monorepo, importados pelo nome: reprova como o ciclo dentro de um app.
import { label } from "@fixture/ui/package-cycle";

export const coreLabel = (): string => label();
