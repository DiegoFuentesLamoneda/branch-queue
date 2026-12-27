"""Pruebas del gestor de colas por servicio. Solo usa unittest (librería estándar).

Ejecutar con:  python -m unittest -v
"""

import io
import random
import unittest
from contextlib import redirect_stdout
from dataclasses import FrozenInstanceError
from datetime import datetime
from unittest.mock import patch

from branch_queue import SERVICES, BranchCLI, BranchQueue, EmptyQueueError


def numbers(tickets):
    return [ticket.number for ticket in tickets]


class TestIssueTicket(unittest.TestCase):
    def setUp(self):
        self.queue = BranchQueue()

    def test_registra_los_datos_y_la_hora(self):
        before = datetime.now()
        ticket = self.queue.issue_ticket("  Ana  ", "retiro")
        self.assertEqual((ticket.number, ticket.client_name, ticket.service_type), (1, "Ana", "retiro"))
        self.assertTrue(before <= ticket.issued_at <= datetime.now())

    def test_numeracion_global_entre_servicios(self):
        tickets = [self.queue.issue_ticket("Ana", service) for service in list(SERVICES) * 2]
        self.assertEqual(numbers(tickets), [1, 2, 3, 4, 5, 6])

    def test_no_reutiliza_numeros_tras_llamar(self):
        self.queue.issue_ticket("Ana", "retiro")
        self.queue.call_next("retiro")
        self.assertEqual(self.queue.issue_ticket("Eva", "retiro").number, 2)

    def test_servicio_no_valido_da_un_mensaje_claro(self):
        for service in ("hipoteca", "", "Deposito", None):
            with self.subTest(service=service):
                with self.assertRaisesRegex(ValueError, "Tipo de servicio no válido.*deposito"):
                    self.queue.issue_ticket("Ana", service)

    def test_rechaza_nombres_vacios(self):
        for name in ("", "   ", None):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.queue.issue_ticket(name, "retiro")

    def test_un_intento_fallido_no_gasta_numero(self):
        for name, service in (("Ana", "hipoteca"), ("", "retiro")):
            with self.assertRaises(ValueError):
                self.queue.issue_ticket(name, service)
        self.assertEqual(self.queue.stats()["total"], 0)
        self.assertEqual(self.queue.issue_ticket("Eva", "retiro").number, 1)

    def test_el_ticket_es_inmutable(self):
        ticket = self.queue.issue_ticket("Ana", "retiro")
        with self.assertRaises(FrozenInstanceError):
            ticket.number = 99


class TestQueueOperations(unittest.TestCase):
    def setUp(self):
        self.queue = BranchQueue()

    def test_fifo_dentro_de_cada_servicio(self):
        for service in ("retiro", "deposito", "retiro", "deposito", "retiro"):
            self.queue.issue_ticket("Cliente", service)
        self.assertEqual([self.queue.call_next("retiro").number for _ in range(3)], [1, 3, 5])
        self.assertEqual([self.queue.call_next("deposito").number for _ in range(2)], [2, 4])

    def test_llamar_a_un_servicio_no_toca_los_demas(self):
        self.queue.issue_ticket("Ana", "retiro")
        self.queue.issue_ticket("Luis", "deposito")
        self.queue.call_next("deposito")
        self.assertEqual(self.queue.peek_next("retiro").client_name, "Ana")

    def test_peek_no_extrae(self):
        self.queue.issue_ticket("Ana", "retiro")
        self.assertIs(self.queue.peek_next("retiro"), self.queue.peek_next("retiro"))
        self.assertEqual(self.queue.stats()["retiro"], 1)

    def test_cola_vacia_aunque_haya_gente_en_otro_servicio(self):
        self.queue.issue_ticket("Ana", "retiro")
        for operation in (self.queue.call_next, self.queue.peek_next):
            with self.subTest(operation=operation.__name__):
                with self.assertRaisesRegex(EmptyQueueError, "Depósitos"):
                    operation("deposito")

    def test_servicio_no_valido_al_llamar(self):
        for operation in (self.queue.call_next, self.queue.peek_next):
            with self.subTest(operation=operation.__name__), self.assertRaises(ValueError):
                operation("hipoteca")

    def test_list_waiting_agrupa_en_orden_y_devuelve_copias(self):
        for service in ("retiro", "deposito", "retiro"):
            self.queue.issue_ticket("Cliente", service)
        waiting = self.queue.list_waiting()
        self.assertEqual(
            {service: numbers(tickets) for service, tickets in waiting.items()},
            {"deposito": [2], "retiro": [1, 3], "gestion_cuenta": []},
        )
        waiting["retiro"].clear()
        self.assertEqual(self.queue.stats()["retiro"], 2)

    def test_stats(self):
        self.assertEqual(
            self.queue.stats(), {"deposito": 0, "retiro": 0, "gestion_cuenta": 0, "total": 0}
        )
        self.queue.issue_ticket("Ana", "retiro")
        self.queue.issue_ticket("Luis", "deposito")
        self.assertEqual(
            self.queue.stats(), {"deposito": 1, "retiro": 1, "gestion_cuenta": 0, "total": 2}
        )

    def test_coincide_con_una_lista_unica(self):
        """Miles de operaciones al azar contra la solución lenta pero evidente."""
        rng = random.Random(42)
        shared = []
        for _ in range(3000):
            service = rng.choice(list(SERVICES))
            if rng.random() < 0.55:
                shared.append(self.queue.issue_ticket("Cliente", service))
                continue
            expected = next((t for t in shared if t.service_type == service), None)
            if expected is None:
                with self.assertRaises(EmptyQueueError):
                    self.queue.call_next(service)
            else:
                self.assertIs(self.queue.call_next(service), expected)
                shared.remove(expected)
        self.assertEqual(self.queue.stats()["total"], len(shared))


class TestCLI(unittest.TestCase):
    def run_cli(self, *answers):
        """Ejecuta el menú con esas respuestas y devuelve (cola, texto mostrado).
        Una respuesta que sea una excepción se lanza en lugar de devolverse."""
        queue = BranchQueue()
        output = io.StringIO()
        with patch("builtins.input", side_effect=answers), redirect_stdout(output):
            BranchCLI(queue).run()
        return queue, output.getvalue()

    def test_emitir_y_llamar(self):
        queue, output = self.run_cli("1", "Ana", "2", "", "2", "retiro", "", "0")
        self.assertIn("Ticket emitido: nº 1, Ana", output)
        self.assertIn("Pasa a Retiros: nº 1, Ana", output)
        self.assertEqual(queue.stats()["total"], 0)

    def test_ver_siguiente_lista_y_estadisticas(self):
        queue, output = self.run_cli("1", "Ana", "2", "", "3", "2", "", "4", "", "5", "", "0")
        self.assertIn("Siguiente en Retiros: nº 1, Ana", output)
        self.assertIn("  1. nº 1, Ana", output)
        self.assertIn("(nadie en espera)", output)
        self.assertIn("Total: 1", output)
        self.assertEqual(queue.stats()["total"], 1)

    def test_opcion_no_valida(self):
        _, output = self.run_cli("9", "", "abc", "", "", "", "0")
        self.assertEqual(output.count("Opción no válida"), 3)

    def test_cola_vacia_no_rompe_el_menu(self):
        _, output = self.run_cli("2", "1", "", "3", "1", "", "0")
        self.assertEqual(output.count("No hay clientes en espera para Depósitos."), 2)
        self.assertIn("Hasta luego.", output)

    def test_servicio_no_valido_vuelve_a_preguntar(self):
        queue, output = self.run_cli("1", "Ana", "hipoteca", "7", "DEPOSITO", "", "0")
        self.assertEqual(output.count("Servicio no válido"), 2)
        self.assertEqual(queue.stats()["deposito"], 1)

    def test_enter_cancela(self):
        queue, output = self.run_cli("1", "", "", "1", "Ana", "", "", "2", "", "", "0")
        self.assertEqual(output.count("Cancelado."), 3)
        self.assertEqual(queue.stats()["total"], 0)

    def test_ctrl_c_y_fin_de_entrada_salen_sin_error(self):
        for signal in (KeyboardInterrupt, EOFError):
            with self.subTest(signal=signal.__name__):
                _, output = self.run_cli("1", "Ana", signal)
                self.assertIn("Hasta luego.", output)


if __name__ == "__main__":
    unittest.main()
