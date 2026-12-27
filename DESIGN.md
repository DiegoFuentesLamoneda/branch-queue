# Notas de diseño

## 1. Por qué una cola por tipo de servicio

`BranchQueue` guarda una `deque` por servicio y un único contador de tickets. Cada agente atiende un
solo servicio, así que su siguiente cliente es siempre **el primero de su cola**.

Con una única lista compartida, `call_next("deposito")` tendría que recorrerla hasta encontrar el
primer depósito. Si hay 200 retiros delante, mira 200 tickets que no le sirven, y después hay que
sacar uno de en medio de la lista. Con colas separadas, esos 200 retiros no influyen.

Con *n* clientes en espera en total:

| Operación | Una `deque` por servicio (elegida) | Una lista compartida |
|---|---|---|
| `issue_ticket` | O(1) | O(1) |
| `call_next` | **O(1)** | O(n): buscar y sacar de en medio |
| `peek_next` | **O(1)** | O(n): buscar |
| `list_waiting` | O(n), ya agrupado | O(n), hay que agrupar |
| `stats` | O(1) | O(n): contar |

El número de servicios es fijo (tres), por eso recorrerlos en `stats` cuenta como O(1).

**Por qué `deque` y no `list`:** `list.pop(0)` desplaza a todos los que quedan detrás, O(n).
`deque.popleft()` es O(1).

### Decisiones relacionadas

- **El contador es global y está fuera de las colas.** Con un contador por servicio, dos clientes
  podrían tener el mismo número.
- **Primero se valida y después se incrementa el contador.** Un intento fallido no deja huecos en la
  numeración.
- **El orden lo da la posición en la cola, no `issued_at`.** Si se ajusta el reloj del sistema, el
  orden de atención no cambia.
- **Una cola vacía lanza `EmptyQueueError`, no devuelve `None`.** Quien llama no puede confundir
  «no hay nadie» con un ticket. El menú la captura y muestra el mensaje.

## 2. Dos agentes del mismo servicio llaman a la vez

El programa usa un solo hilo, así que `BranchQueue` **no lleva bloqueo**. Esto es lo que habría que
resolver antes de compartirla entre varios agentes.

### Qué puede fallar

`call_next` hace dos pasos: **comprobar** que hay alguien y **sacarlo**. Entre los dos puede colarse
otro agente:

- **Queda un solo cliente.** Los agentes A y B ven que la cola no está vacía. A lo saca, y B recibe un
  `IndexError` en lugar de `EmptyQueueError`.
- **El mismo cliente, llamado dos veces.** Ocurre si se mira quién es el siguiente, se le llama y se
  le retira de la cola después: entre medias, B mira y ve a la misma persona. Es lo que pasaría
  usando `peek_next` para llamar.

Dos agentes de servicios distintos no compiten al llamar, porque cada uno saca de su cola.

### Qué mutación va primero

**Lo primero es retirar el ticket de la cola (`popleft`); solo después se anuncia y se atiende al
cliente.** En cuanto sale de la cola, ningún otro agente puede verlo.

Comprobar y retirar deben ser, además, un solo paso indivisible, protegido por un `Lock`:

```python
def call_next(self, service_type):
    with self._lock:
        return self._waiting_queue_for(service_type).popleft()
```

El orden completo sería:

1. Tomar el bloqueo.
2. Comprobar que hay alguien y retirar su ticket de la cola.
3. Anotarlo como «en atención» con este agente.
4. Soltar el bloqueo.
5. Anunciar el número y atender, ya sin bloqueo, para no parar a los demás.

Con un solo cliente en espera, el agente que entra primero se lo lleva y el segundo recibe
`EmptyQueueError`. El paso 3 evita el problema contrario: si el puesto del agente falla justo
después del paso 2, el cliente no desaparece del sistema.

### `issue_ticket` necesita el mismo bloqueo

Incrementar el contador es leer, sumar y guardar. Dos quioscos a la vez podrían leer el mismo valor y
emitir dos tickets con el mismo número. Asignar el número y encolar deben ir dentro del mismo bloqueo;
si no, el ticket 8 podría entrar en la cola antes que el 7.

### Si los agentes están en máquinas distintas

Un `Lock` de Python solo protege dentro de un proceso. Con varios quioscos y puestos, la cola tendría
que vivir en un sistema compartido que haga la misma retirada de forma atómica, por ejemplo una base
de datos con transacciones.
