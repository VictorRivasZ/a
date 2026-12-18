# Canal Mayorista: integración de "Medidas de protección comercial"

Fuente: conversación compartida "Medidas de protección comercial" (ChatGPT, compartida en Teams el 17/12/2026).
Destino: Canal Mayorista de prueba (servidor de laboratorio, puerto 8082, acceso por túnel SSH).
Estado: propuesta. Falta contrastarla con el código real de Canal Mayorista, que no estuvo disponible al escribir esto.

---

## 1. Qué dice la conversación (resumen)

La conversación avanza en tres pasos:

1. **50 medidas de disuasión** contra extorsión ("la maña") y contra vendedores de piso desleales, en 5 grupos:
   identidad y exposición, vendedores y competencia desleal, seguridad digital, extorsión e infiltración, y continuidad.
2. **Seguridad desde el diseño del software**: seguridad y privacidad desde el diseño, confianza cero
   (ningún usuario obtiene confianza automática), control de acceso por roles y por atributos,
   seguridad por fila en la base de datos, bitácora inalterable, gobierno de activos digitales.
3. **Cambio de modelo**: la plataforma es un **mercado con muchos vendedores** (estilo Mercado Libre o Alibaba),
   así que propone una arquitectura multiempresa con aislamiento por empresa, 16 módulos, 5 etapas
   y un documento maestro llamado SDCA-MP (Secure Digital Commerce Architecture – Marketplace Platform,
   Arquitectura Segura de Comercio Digital para Plataforma de Mercado).

La conversación se cortó con cuatro decisiones pendientes (ver sección 6).

## 2. Valoración

**Lo sólido**
- Separar **producto maestro** de **oferta de cada vendedor**. Es la pieza central de un canal mayorista
  con varios proveedores y debe estar en el modelo de datos desde el principio.
- Comprobar permisos **en el servidor y en la base de datos**, no solo ocultando botones.
- La empresa debe ser **dueña** del dominio, el código, la base de datos, las cuentas de publicidad, WhatsApp Business y la pasarela de pago.
- Empezar con **un solo programa bien dividido en módulos** y PostgreSQL con esquemas separados, sin microservicios todavía.
- La referencia legal es correcta: la nueva LFPDPPP (Ley Federal de Protección de Datos Personales en Posesión de los Particulares)
  se publicó en el DOF (Diario Oficial de la Federación) el 20 de marzo de 2025.

**Lo que hay que ajustar para un canal mayorista**
- **Contradicción de precios**: la medida 13 dice "publicar precios" y las 31-32 dicen "no publicar volúmenes ni inventarios".
  En mayoreo se resuelve así: precio de referencia público; **listas de mayoreo y medio mayoreo solo para compradores verificados**.
- **Inventario**: mostrar disponibilidad por rangos ("disponible", "bajo pedido", "entrega en N días"), nunca existencias exactas ni ubicación de bodegas.
- **Compradores**: en mayoreo el comprador también es una empresa. Hay que verificarlo, con RFC (Registro Federal de Contribuyentes)
  y datos fiscales, antes de mostrarle precios de volumen.
- **Alcance**: 16 módulos y 5 etapas es demasiado para una versión de prueba. Abajo está el recorte mínimo.
- **Lo que faltó**: crédito comercial a clientes (límites y plazos) y la relación con proveedores
  (precios de compra y tiempos de suministro), que es justo el sistema de compras que se pidió en esta misma sesión.

## 3. Cómo encaja en Canal Mayorista

| Pieza de la conversación | En Canal Mayorista |
| --- | --- |
| Multiempresa (cada participante con sus datos) | Cada **proveedor o mayorista** es una empresa; ve y edita solo sus ofertas, precios y pedidos. |
| Producto maestro vs. oferta por vendedor | Catálogo único de productos; cada proveedor publica su oferta: precio por nivel, mínimo de compra y tiempo de entrega. |
| Niveles de precio | `MENUDEO`, `MEDIO_MAYOREO`, `MAYOREO`, `CLIENTE_DISTINGUIDO`. Son las mismas columnas que ya tiene el directorio de negocios en Drive. |
| Prospectos del canal y no del vendedor | Cada vendedor ve solo los clientes que tiene asignados; nadie puede exportar la cartera completa. |
| Bitácora inalterable | Cada cambio de precio, oferta, permiso y pedido queda registrado, sin poder borrarse. |
| Gobierno de activos digitales | Un registro de dominio, servidor, repositorio, cuentas de pago, WhatsApp y publicidad: quién es titular y quién tiene acceso. |
| Riesgo y confianza (MTRM) | Verificación de proveedores y compradores, aviso de cambios bruscos de precio y límite de descargas. |
| Sistema de compras (pedido anterior) | Proveedores, sus precios de compra y sus tiempos de suministro alimentan el campo "entrega en N días" de cada oferta. |

## 4. Modelo de datos mínimo propuesto (PostgreSQL)

Es un borrador para adaptar a las tablas que ya existan en Canal Mayorista.

```sql
-- Empresas participantes (proveedores, mayoristas, compradores empresariales)
CREATE TABLE empresas (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tipo          text NOT NULL CHECK (tipo IN ('PROVEEDOR','MAYORISTA','COMPRADOR','PLATAFORMA')),
  razon_social  text NOT NULL,
  rfc           text UNIQUE,
  verificada    boolean NOT NULL DEFAULT false,
  verificada_en timestamptz,
  creada_en     timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE usuarios (
  id        uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  correo    text UNIQUE NOT NULL,
  mfa_ok    boolean NOT NULL DEFAULT false,
  activo    boolean NOT NULL DEFAULT true
);

-- Un usuario puede pertenecer a varias empresas, con un rol en cada una
CREATE TABLE membresias (
  usuario_id uuid REFERENCES usuarios(id),
  empresa_id uuid REFERENCES empresas(id),
  rol        text NOT NULL CHECK (rol IN ('DUENO','ADMIN','VENDEDOR','COMPRAS','ATENCION','AUDITOR')),
  PRIMARY KEY (usuario_id, empresa_id)
);

-- Catálogo maestro: un producto, muchas ofertas
CREATE TABLE productos (
  id        uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  sku       text UNIQUE,
  nombre    text NOT NULL,
  categoria text,
  unidad    text NOT NULL            -- pieza, caja, kg, bulto...
);

CREATE TABLE ofertas (
  id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  empresa_id       uuid NOT NULL REFERENCES empresas(id),
  producto_id      uuid NOT NULL REFERENCES productos(id),
  minimo_compra    numeric NOT NULL DEFAULT 1,
  dias_entrega     int,              -- viene del sistema de compras (tiempo de suministro)
  disponibilidad   text NOT NULL CHECK (disponibilidad IN ('DISPONIBLE','BAJO_PEDIDO','AGOTADO')),
  activa           boolean NOT NULL DEFAULT true,
  UNIQUE (empresa_id, producto_id)
);

CREATE TABLE precios_oferta (
  oferta_id    uuid REFERENCES ofertas(id),
  nivel        text CHECK (nivel IN ('MENUDEO','MEDIO_MAYOREO','MAYOREO','CLIENTE_DISTINGUIDO')),
  precio       numeric(12,2) NOT NULL CHECK (precio > 0),
  vigente_desde timestamptz NOT NULL DEFAULT now(),
  vigente_hasta timestamptz,         -- promociones con vigencia definida (medida 14)
  PRIMARY KEY (oferta_id, nivel, vigente_desde)
);

-- Bitácora: solo se agregan registros
CREATE TABLE bitacora (
  id          bigserial PRIMARY KEY,
  momento     timestamptz NOT NULL DEFAULT now(),
  usuario_id  uuid,
  empresa_id  uuid,
  accion      text NOT NULL,         -- PRECIO_CAMBIADO, EXPORTACION, LOGIN_FALLIDO...
  entidad     text,
  entidad_id  text,
  antes       jsonb,
  despues     jsonb
);
REVOKE UPDATE, DELETE ON bitacora FROM PUBLIC;

-- Aislamiento: cada empresa ve solo sus ofertas
ALTER TABLE ofertas ENABLE ROW LEVEL SECURITY;
CREATE POLICY ofertas_de_mi_empresa ON ofertas
  USING (empresa_id = current_setting('app.empresa_id')::uuid);
-- La aplicación fija app.empresa_id en el servidor a partir de la sesión,
-- nunca a partir de un dato enviado por el navegador.
```

Pendiente de la etapa siguiente: `pedidos`, `pedido_partidas`, `pagos`, `comisiones`, `envios`, `clientes_asignados` (cartera por vendedor) y `activos_digitales`.

## 5. Plan por etapas para la versión de prueba

| Etapa | Qué | Criterio para darla por terminada |
| --- | --- | --- |
| 1. Fundamentos | Empresas, usuarios, membresías, roles, bitácora y aislamiento por empresa | Un proveedor no puede ver ni editar la oferta de otro, ni siquiera cambiando el identificador en la petición. |
| 2. Catálogo mayorista | Productos maestros, ofertas, precios por nivel, disponibilidad por rangos | Un visitante no verificado solo ve el precio de referencia; uno verificado ve el precio de su nivel. |
| 3. Pedidos | Carrito con varios proveedores, pedido dividido por proveedor, confirmación digital | Cada proveedor recibe solo sus partidas, y el pedido queda en la bitácora. |
| 4. Compras y suministro | Conectar el sistema de compras: precios de compra y tiempos de entrega de proveedores | `dias_entrega` se calcula a partir del historial real de suministro. |
| 5. Publicidad y crecimiento | Posiciones patrocinadas, promociones con vigencia, panel de indicadores | Se cobran las posiciones y los reportes muestran solo datos agregados. |

Controles operativos (no son código) para aplicar desde ya:
- Teléfono, correo y WhatsApp Business exclusivos del canal; nunca los personales.
- No publicar volúmenes de venta, inventario exacto, direcciones de bodega ni fotos de vehículos o del dueño.
- Cobros solo por medios con registro (transferencia SPEI, Sistema de Pagos Electrónicos Interbancarios; o pasarela de pago).
- Protocolo escrito para llamadas de amenaza: no negociar, documentar, llamar al 911 si hay peligro y al 089 para denunciar de forma anónima.
- Registro de titularidad: dominio, servidor (el de laboratorio incluido), repositorio y cuentas a nombre de la empresa, con un segundo acceso de recuperación.

## 6. Decisiones que quedaron pendientes

La conversación terminó preguntando esto. Recomendación entre paréntesis:

1. **Alta de empresas**: abierta, cerrada o mixta. *(Mixta: cualquiera se registra, pero solo ve precios de mayoreo cuando ya fue verificada.)*
2. **Control comercial**: centralizado, independiente o mixto. *(Mixto: la plataforma pone las reglas y la seguridad; cada proveedor maneja sus precios y existencias.)*
3. **Alcance geográfico**: México primero. *(Sí, por la LFPDPPP y la facturación electrónica.)*
4. **Cobro**: comisión, publicidad, membresías o combinado. *(Membresía de proveedor y posiciones patrocinadas al principio; la comisión cuando ya pasen pagos por la plataforma.)*

## 7. Siguiente paso concreto

Cuando la Mac esté disponible:
1. Abrir el túnel de Canal Mayorista de prueba y revisar qué tablas y roles existen hoy.
2. Comparar con la sección 4 y anotar las diferencias.
3. Ejecutar la etapa 1 y su prueba de aislamiento antes de agregar cualquier otra función.
