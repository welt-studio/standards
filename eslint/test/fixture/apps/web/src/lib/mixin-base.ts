// Caso: instância de subclasse cuja base é montada por mixin, na forma que o Babylon publica no
// `.d.ts` do `StandardMaterial`, atribuída ao tipo da classe-mãe passa: o
// `no-unsafe-class-instance-assignment` fica desligado.
class Material {
  readonly name = "material";
}

declare const MaterialBase: (new () => { extra: number }) & typeof Material;

class StandardMaterial extends MaterialBase {}

export const material: Material = new StandardMaterial();
