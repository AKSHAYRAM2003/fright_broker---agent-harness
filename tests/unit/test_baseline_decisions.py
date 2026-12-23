"""
Regression tests for the broker decision step: only an explicit approval may book
a trip, the card must name the right transporter, and vehicle checks must be real.

Run: python3 -m unittest tests/test_broker_decisions.py
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from harness.domain.schemas import LoadStatus, VehicleCompliance
from harness.baseline.orchestrator import FreightOperationsOrchestrator

INQUIRY = (
    "Need 32ft MXL Container from Peenya, Bengaluru to Bhiwandi, Maharashtra. "
    "{weight} MT Pharmaceutical goods. Target rate is 52k."
)
TRUCK = "KA04MF5678"


class BrokerDecisionTest(unittest.TestCase):
    def setUp(self):
        self.orch = FreightOperationsOrchestrator(tenant_id="test")

    def new_load(self, weight=14):
        res = self.orch.handle_shipper_inquiry("Shipper", "+910000000000", INQUIRY.format(weight=weight))
        return res["load_id"]

    def quote(self, load_id, transporter_id, message):
        res = self.orch.handle_transporter_quote(load_id, transporter_id, message)
        return self.orch.action_queue.actions[res["broker_action_required"]["action_id"]]

    def decide(self, action, choice, **kwargs):
        return self.orch.approve_and_book_transporter(action.id, choice, vehicle_number=TRUCK, **kwargs)

    def assert_not_booked(self, load_id, expected_status):
        self.assertEqual(self.orch.memory.trips, {})
        self.assertEqual(self.orch.memory.get_load(load_id).status, expected_status)

    # --- Broker's choice is respected ---

    def test_reject_does_not_book(self):
        load_id = self.new_load()
        action = self.quote(load_id, "TR_01", "44k final")
        res = self.decide(action, "Reject")
        self.assert_not_booked(load_id, LoadStatus.RFQ_DISPATCHED)
        self.assertNotIn("trip_id", res)
        self.assertEqual(action.status, "REJECTED")

    def test_rejected_quote_is_not_offered_again(self):
        load_id = self.new_load()
        self.decide(self.quote(load_id, "TR_01", "44k final"), "Reject")
        action = self.quote(load_id, "TR_03", "47k final")
        self.assertEqual(action.data_payload["transporter_id"], "TR_03")

    def test_counter_offer_does_not_book(self):
        load_id = self.new_load()
        self.decide(self.quote(load_id, "TR_01", "44k final"), "Counter-Offer")
        self.assert_not_booked(load_id, LoadStatus.RFQ_DISPATCHED)

    def test_margin_alert_counter_does_not_book(self):
        load_id = self.new_load()
        action = self.quote(load_id, "TR_01", "51k final")
        self.decide(action, action.options[0])
        self.assert_not_booked(load_id, LoadStatus.RFQ_DISPATCHED)

    def test_rate_increase_request_keeps_decision_open(self):
        load_id = self.new_load()
        action = self.quote(load_id, "TR_01", "51k final")
        self.decide(action, "Request Rate Increase from Shipper")
        self.assert_not_booked(load_id, LoadStatus.PENDING_BROKER_APPROVAL)
        self.assertEqual(action.status, "PENDING")

    def test_manual_override_books(self):
        load_id = self.new_load()
        action = self.quote(load_id, "TR_01", "51k final")
        res = self.decide(action, "Manual Override & Book")
        self.assertEqual(res["status"], "BOOKED")
        self.assertEqual(action.status, "APPROVED")

    def test_plain_approval_cannot_bypass_margin_alert(self):
        load_id = self.new_load()
        action = self.quote(load_id, "TR_01", "51k final")
        with self.assertRaises(ValueError):
            self.decide(action, "Approve & Book")
        self.assert_not_booked(load_id, LoadStatus.PENDING_BROKER_APPROVAL)

    def test_resolved_card_cannot_be_used_again(self):
        load_id = self.new_load()
        action = self.quote(load_id, "TR_01", "44k final")
        self.decide(action, "Reject")
        with self.assertRaises(ValueError):
            self.decide(action, "Approve & Book")
        self.assert_not_booked(load_id, LoadStatus.RFQ_DISPATCHED)

    # --- Card names the transporter whose quote is being approved ---

    def test_card_names_best_transporter_not_latest(self):
        load_id = self.new_load()
        self.quote(load_id, "TR_01", "44k final")
        action = self.quote(load_id, "TR_03", "47k final")
        self.assertIn("Sharma Road Carriers", action.description)
        self.assertNotIn("Karnataka-Maharashtra", action.description)

    # --- Vehicle compliance ---

    def test_unchecked_vehicle_is_not_marked_verified(self):
        load_id = self.new_load()
        res = self.decide(self.quote(load_id, "TR_01", "44k final"), "Approve & Book")
        self.assertFalse(self.orch.memory.get_trip(res["trip_id"]).compliance.is_vahan_verified)
        self.assertFalse(res["vehicle_verified"])

    def test_verified_vehicle_is_recorded(self):
        load_id = self.new_load()
        record = VehicleCompliance(vehicle_number=TRUCK, is_vahan_verified=True)
        res = self.decide(self.quote(load_id, "TR_01", "44k final"), "Approve & Book", vehicle_compliance=record)
        self.assertTrue(res["vehicle_verified"])

    def test_expired_papers_block_booking_and_keep_card_open(self):
        load_id = self.new_load()
        action = self.quote(load_id, "TR_01", "44k final")
        record = VehicleCompliance(vehicle_number=TRUCK, is_vahan_verified=True, insurance_valid=False)
        res = self.decide(action, "Approve & Book", vehicle_compliance=record)
        self.assertIn("insurance", res["compliance_violations"][0])
        self.assert_not_booked(load_id, LoadStatus.PENDING_BROKER_APPROVAL)
        self.assertEqual(action.status, "PENDING")

    def test_overweight_load_blocks_booking(self):
        load_id = self.new_load(weight=25)  # 32ft MXL limit is 18T
        res = self.decide(self.quote(load_id, "TR_01", "44k final"), "Approve & Book")
        self.assertIn("overload", res["compliance_violations"][0])
        self.assert_not_booked(load_id, LoadStatus.PENDING_BROKER_APPROVAL)

    def test_record_for_another_vehicle_is_refused(self):
        load_id = self.new_load()
        action = self.quote(load_id, "TR_01", "44k final")
        record = VehicleCompliance(vehicle_number="MH12XX0001", is_vahan_verified=True)
        with self.assertRaises(ValueError):
            self.decide(action, "Approve & Book", vehicle_compliance=record)
        self.assert_not_booked(load_id, LoadStatus.PENDING_BROKER_APPROVAL)


if __name__ == "__main__":
    unittest.main()
