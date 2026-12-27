"""Gestor de colas por servicio de una sucursal bancaria.

Side project de 4Geeks. Usa únicamente la librería estándar de Python.
"""

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime

# Tipos de servicio y el texto con el que se muestran.
SERVICES = {
    "deposito": "Depósitos",
    "retiro": "Retiros",
    "gestion_cuenta": "Gestión de cuenta",
}


class EmptyQueueError(Exception):
    """Se ha pedido el siguiente cliente de un servicio y no hay nadie esperando."""


@dataclass(frozen=True)
class Ticket:
    """El ticket de un cliente. Es inmutable: una vez emitido, ni el número
    ni el servicio pueden cambiar."""

    number: int
    client_name: str
    service_type: str
    issued_at: datetime = field(default_factory=datetime.now)


class BranchQueue:
    """Una cola (deque) por tipo de servicio y un contador global de tickets.

    Las colas son independientes: llamar al siguiente de un servicio no mira
    a los clientes de los demás.
    """

    def __init__(self):
        self._queues = {service: deque() for service in SERVICES}
        self._last_number = 0

    def issue_ticket(self, client_name, service_type):
        """Crea un ticket, lo pone al final de la cola de su servicio y lo devuelve. O(1).

        Lanza ValueError si el nombre está vacío o el servicio no existe. En ese
        caso no se gasta ningún número.
        """
        queue = self._queue_for(service_type)
        if not isinstance(client_name, str) or not client_name.strip():
            raise ValueError("El nombre del cliente no puede estar vacío.")
        self._last_number += 1
        ticket = Ticket(self._last_number, client_name.strip(), service_type)
        queue.append(ticket)
        return ticket

    def call_next(self, service_type):
        """Extrae y devuelve el siguiente ticket del servicio. O(1).

        Lanza EmptyQueueError si no hay nadie esperando.
        """
        return self._waiting_queue_for(service_type).popleft()

    def peek_next(self, service_type):
        """Devuelve el siguiente ticket del servicio sin extraerlo. O(1).

        Lanza EmptyQueueError si no hay nadie esperando.
        """
        return self._waiting_queue_for(service_type)[0]

    def list_waiting(self):
        """Devuelve {servicio: [tickets en orden de atención]}. O(n).

        Las listas son copias: modificarlas no altera las colas.
        """
        return {service: list(queue) for service, queue in self._queues.items()}

    def stats(self):
        """Devuelve cuántos clientes esperan por servicio, más la clave "total"."""
        counts = {service: len(queue) for service, queue in self._queues.items()}
        return {**counts, "total": sum(counts.values())}

    def _queue_for(self, service_type):
        """Devuelve la cola del servicio. Lanza ValueError si no existe."""
        if service_type not in SERVICES:
            raise ValueError(
                f"Tipo de servicio no válido: {service_type!r}. "
                f"Debe ser uno de: {', '.join(SERVICES)}."
            )
        return self._queues[service_type]

    def _waiting_queue_for(self, service_type):
        """Como _queue_for, pero exige que haya alguien esperando."""
        queue = self._queue_for(service_type)
        if not queue:
            raise EmptyQueueError(f"No hay clientes en espera para {SERVICES[service_type]}.")
        return queue


class BranchCLI:
    """Menú de texto. Pide datos y muestra resultados; los números y el orden
    de atención los decide siempre BranchQueue."""

    def __init__(self, queue):
        self._queue = queue
        self._options = {
            "1": ("Emitir un ticket", self._issue_ticket),
            "2": ("Llamar al siguiente cliente", self._call_next),
            "3": ("Ver quién es el siguiente", self._show_next),
            "4": ("Ver la lista de espera", self._show_waiting),
            "5": ("Ver estadísticas", self._show_stats),
        }

    def run(self):
        """Muestra el menú en bucle hasta que el usuario elige salir."""
        try:
            while True:
                self._show_menu()
                choice = input("Elige una opción: ").strip()
                if choice == "0":
                    break
                print()
                self._run_option(choice)
                # Sin esta pausa, el menú se pinta justo debajo y tapa la respuesta.
                input("\nPulsa Enter para volver al menú...")
        except (KeyboardInterrupt, EOFError):
            # Ctrl+C, o Ctrl+Z / Ctrl+D: se sale igual que con la opción 0.
            print()
        print("Hasta luego.")

    def _run_option(self, choice):
        if choice not in self._options:
            print("Opción no válida. Escribe un número del 0 al 5.")
            return
        _, action = self._options[choice]
        try:
            action()
        except EmptyQueueError as error:
            print(error)

    def _show_menu(self):
        print(f"\n=== BANCO MERIDIONAL ({self._queue.stats()['total']} en espera) ===")
        for key, (label, _) in self._options.items():
            print(f"  {key}) {label}")
        print("  0) Salir")

    def _issue_ticket(self):
        name = input("Nombre del cliente (Enter para cancelar): ").strip()
        if not name:
            print("Cancelado.")
            return
        service = self._ask_service()
        if service is None:
            print("Cancelado.")
            return
        ticket = self._queue.issue_ticket(name, service)
        print(f"Ticket emitido: {self._describe(ticket)} - {SERVICES[service]}")

    def _call_next(self):
        service = self._ask_service()
        if service is None:
            print("Cancelado.")
            return
        ticket = self._queue.call_next(service)
        print(f"Pasa a {SERVICES[service]}: {self._describe(ticket)}")

    def _show_next(self):
        service = self._ask_service()
        if service is None:
            print("Cancelado.")
            return
        ticket = self._queue.peek_next(service)
        print(f"Siguiente en {SERVICES[service]}: {self._describe(ticket)}")

    def _show_waiting(self):
        for service, tickets in self._queue.list_waiting().items():
            print(f"{SERVICES[service]}:")
            if not tickets:
                print("  (nadie en espera)")
            for position, ticket in enumerate(tickets, start=1):
                print(f"  {position}. {self._describe(ticket)}")

    def _show_stats(self):
        stats = self._queue.stats()
        for service, label in SERVICES.items():
            print(f"  {label}: {stats[service]}")
        print(f"  Total: {stats['total']}")

    def _ask_service(self):
        """Pide el servicio, por número o por nombre, hasta que sea válido.
        Devuelve None si se cancela."""
        choices = {str(number): service for number, service in enumerate(SERVICES, start=1)}
        options = ", ".join(f"{number} = {service}" for number, service in choices.items())
        while True:
            text = input(f"Servicio ({options}; Enter para cancelar): ").strip().lower()
            if not text:
                return None
            service = choices.get(text, text)
            if service in SERVICES:
                return service
            print(f"Servicio no válido: {text!r}. Escribe un número del 1 al {len(choices)}.")

    @staticmethod
    def _describe(ticket):
        return f"nº {ticket.number}, {ticket.client_name} (llegó a las {ticket.issued_at:%H:%M:%S})"


def main():
    BranchCLI(BranchQueue()).run()


if __name__ == "__main__":
    main()
