# Branch Queue: gestor de cola por servicio

Programa de terminal que gestiona los turnos de una sucursal bancaria. Cada cliente toma un ticket
numerado para un servicio (depósitos, retiros o gestión de cuenta) y cada agente llama al siguiente
de su servicio al instante, sin recorrer el resto de la sala de espera.

Escrito solo con la **librería estándar de Python**. No hay nada que instalar.

## Cómo ejecutarlo

Requiere Python 3.8 o superior.

```bash
git clone https://github.com/DiegoFuentesLamoneda/branch-queue.git
cd branch-queue
python branch_queue.py
```

## El menú

```
=== BANCO MERIDIONAL (3 en espera) ===
  1) Emitir un ticket
  2) Llamar al siguiente cliente
  3) Ver quién es el siguiente
  4) Ver la lista de espera
  5) Ver estadísticas
  0) Salir
```

Ana llega para un retiro, Luis para un depósito y Eva para un retiro. La opción 4 muestra:

```
Depósitos:
  1. nº 2, Luis (llegó a las 10:33:12)
Retiros:
  1. nº 1, Ana (llegó a las 10:31:20)
  2. nº 3, Eva (llegó a las 10:35:51)
Gestión de cuenta:
  (nadie en espera)
```

El servicio se elige por número (`1`) o por nombre (`deposito`). Los datos no se guardan: al salir,
las colas se pierden.

## Usar la cola desde otro programa

`BranchQueue` no depende del menú:

```python
from branch_queue import BranchQueue

queue = BranchQueue()
queue.issue_ticket("Ana", "retiro")
queue.issue_ticket("Luis", "deposito")

queue.peek_next("deposito").client_name  # 'Luis' (sigue en la cola)
queue.stats()                            # {'deposito': 1, 'retiro': 1, 'gestion_cuenta': 0, 'total': 2}
queue.call_next("deposito").number       # 2 (ya no está en la cola)
```

| Operación | Qué hace | Con la cola vacía |
|---|---|---|
| `issue_ticket(client_name, service_type)` | Emite un ticket y lo encola | |
| `call_next(service_type)` | Extrae y devuelve el siguiente ticket | Lanza `EmptyQueueError` |
| `peek_next(service_type)` | Devuelve el siguiente sin extraerlo | Lanza `EmptyQueueError` |
| `list_waiting()` | Agrupa los tickets en espera por servicio | Listas vacías |
| `stats()` | Cuenta los clientes por servicio y en total | Todo a 0 |

Un servicio que no existe o un nombre vacío lanzan `ValueError`.

## Pruebas

```bash
python -m unittest -v
```

## Diseño

[DESIGN.md](DESIGN.md) explica por qué hay una cola por servicio en lugar de una lista compartida, y
qué pasaría si dos agentes llamaran al siguiente cliente a la vez.
