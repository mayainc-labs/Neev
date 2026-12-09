"""Work package 13b: supplier bills (API level).

No test here checks a tax rule. The bill stores the GST values as typed. Only the arithmetic total
and the round-off range refuse. Tax-looking checks are warnings (flags).
"""

from dataclasses import dataclass
from decimal import Decimal as D
from typing import Any

import pytest
from sqlalchemy import text

from app.core.config import business_today
from app.core.money import money
from app.modules.purchasing.tests.test_receipts import APPROVALS, PUR, TODAY, W
from app.posting import account_balance, entry_for
from tests.fixtures import add_user

PLAT = "/api/v1/platform"
GST_REGISTRATION = {"gstin": "27AAPFU0939F1ZV", "address": "Pune", "active_from": "2026-04-01"}
OLD_DATE = "2025-02-10"  # a supplier date in a financial year the ERP does not hold


@dataclass
class Bills:
    w: W
    reg: int  # our GST registration
    gstin: int  # the GSTIN of the supplier
    count: int = 0

    def body(self, lines: list[dict[str, Any]], **extra: Any) -> dict[str, Any]:
        """A bill that adds up. The GST values are typed here, as a user would type them."""
        self.count += 1
        taxable = sum(
            (money(D(x["quantity"]) * D(x["bill_rate"])) if x["kind"] == "goods" else D(x["amount"]) for x in lines),
            D(0),
        )
        tax = {k: D(extra.pop(k, "0")) for k in ("cgst", "sgst", "igst", "cess", "round_off")}
        base: dict[str, Any] = {
            "supplier_party_id": self.w.supplier,
            "supplier_gstin_id": self.gstin,
            "company_gst_registration_id": self.reg,
            "supplier_document_kind": "gst_invoice",
            "supplier_bill_number": f"INV/{self.count:04d}",
            "supplier_bill_date": TODAY,
            "bill_total": str(taxable + sum(tax.values(), D(0))),
            "lines": lines,
        }
        return {**base, **{k: str(v) for k, v in tax.items()}, **extra}

    def create(self, lines: list[dict[str, Any]], code: int = 201, **extra: Any) -> Any:
        self.w.act_as(self.w.clerk)
        return self.w.client.post(f"{PUR}/bills", json=self.body(lines, **extra))

    def draft(self, lines: list[dict[str, Any]], **extra: Any) -> dict[str, Any]:
        return self.w.ok(self.create(lines, **extra), 201)

    def submit(self, bill_id: int) -> Any:
        self.w.act_as(self.w.clerk)
        return self.w.client.post(f"{PUR}/bills/{bill_id}/submit")

    def pending(self, lines: list[dict[str, Any]], **extra: Any) -> dict[str, Any]:
        bill = self.draft(lines, **extra)
        return self.w.ok(self.submit(bill["id"]))

    def approve(self, bill_id: int, **body: Any) -> Any:
        return self.w.decide("supplier_bill", bill_id, **body)

    def approved(self, lines: list[dict[str, Any]], **extra: Any) -> dict[str, Any]:
        bill = self.pending(lines, **extra)
        r = self.approve(bill["id"])
        assert r.status_code == 200, r.text
        self.w.act_as(self.w.clerk)
        return self.w.ok(self.w.client.get(f"{PUR}/bills/{bill['id']}"))

    def get(self, bill_id: int) -> dict[str, Any]:
        self.w.act_as(self.w.clerk)
        return self.w.ok(self.w.client.get(f"{PUR}/bills/{bill_id}"))


def goods(line: dict[str, Any], quantity: str, rate: str) -> dict[str, Any]:
    return {"kind": "goods", "receipt_line_id": line["id"], "quantity": quantity, "bill_rate": rate}


def charge(charge_id: int, amount: str) -> dict[str, Any]:
    return {"kind": "charge", "receipt_charge_id": charge_id, "amount": amount}


def grn_approved(w: W, trip: dict[str, Any] | None = None, **extra: Any) -> dict[str, Any]:
    grn = w.grn(trip, **extra)
    w.submit(grn["id"])
    r = w.decide("goods_receipt", grn["id"], override_reason="Checked at the yard")
    assert r.status_code == 200, r.text
    w.act_as(w.clerk)
    return w.ok(w.client.get(f"{PUR}/receipts/{grn['id']}"))


def add_gstin(w: W, party_id: int, gstin: str) -> int:
    w.act_as(w.director)
    return int(w.ok(w.client.post(f"/api/v1/parties/{party_id}/gstins", json={"gstin": gstin}), 201)["id"])


@pytest.fixture
def b(w: W) -> Bills:
    w.act_as(w.director)
    reg = w.ok(w.client.post(f"{PLAT}/gst-registrations", json=GST_REGISTRATION), 201)
    gstin = add_gstin(w, w.supplier, "29AAGCB7383J1Z4")
    return Bills(w, reg["id"], gstin)


def other_supplier_grn(w: W) -> dict[str, Any]:
    w.act_as(w.clerk)
    other = w.client.post("/api/v1/parties", json={"legal_name": "Other Supplier", "kinds": ["supplier"]}).json()["id"]
    order = {
        "supplier_party_id": other,
        "order_date": TODAY,
        "destination_kind": "yard",
        "location_id": w.yard,
        "lines": [
            {
                "variant_id": w.aac,
                "quantity": "10",
                "rate": "40",
                "freight_inclusion": "separate",
                "unloading_inclusion": "separate",
                "other_inclusion": "separate",
            }
        ],
    }
    created = w.ok(w.client.post(f"{PUR}/orders", json=order), 201)
    w.client.post(f"{PUR}/orders/{created['id']}/submit")
    assert w.decide("purchase_order", created["id"]).status_code == 200
    w.act_as(w.clerk)
    order_line = w.client.get(f"{PUR}/orders/{created['id']}").json()["lines"][0]["id"]
    trip = w.trip(lines=[{"variant_id": w.aac, "dispatched_quantity": "10"}], charges=[])
    body = {
        "trip_id": trip["id"],
        "receipt_date": TODAY,
        "lines": [{"trip_line_id": trip["lines"][0]["id"], "order_line_id": order_line, "qty_accepted": "10"}],
    }
    w.act_as(w.clerk)
    grn = w.ok(w.client.post(f"{PUR}/receipts", json=body), 201)
    w.submit(grn["id"])
    assert w.decide("goods_receipt", grn["id"], override_reason="Checked at the yard").status_code == 200
    w.act_as(w.clerk)
    return w.ok(w.client.get(f"{PUR}/receipts/{grn['id']}"))


def supplier_charge_trip(w: W) -> dict[str, Any]:
    """A trip whose 'other' charge is payable to the supplier (for example, a loading fee on the bill)."""
    return w.trip(
        charges=[
            {"charge_kind": "freight", "payee_party_id": w.transporter, "basis": "per_trip", "rate": "1000"},
            {"charge_kind": "other", "payee_party_id": w.supplier, "basis": "per_trip", "rate": "100"},
        ]
    )


def charges_of(w: W, receipt_id: int) -> dict[int, int]:
    """The receipt charges of a receipt: id -> payee."""
    rows = w.session.execute(
        text("SELECT id, payee_party_id FROM pur_receipt_charges WHERE receipt_id = :r ORDER BY id"), {"r": receipt_id}
    )
    return {i: p for i, p in rows}


# --- Tests ----------------------------------------------------------------------------------


def test_create_and_approve_a_bill_over_two_grns(b: Bills) -> None:
    w = b.w
    g1, g2 = grn_approved(w), grn_approved(w)
    lines = [goods(g1["lines"][0], "100", "50"), goods(g1["lines"][1], "10", "300"), goods(g2["lines"][1], "10", "300")]
    bill = b.draft(lines, cgst="360", sgst="360", round_off="0.50")
    assert bill["status"] == "draft" and bill["number"].startswith("SBL/")
    assert D(bill["taxable_value"]) == 11000 and D(bill["bill_total"]) == D("11720.50")
    assert bill["flag"] == "" and D(bill["lines"][0]["amount"]) == 5000 and D(bill["lines"][0]["difference"]) == 0
    assert bill["supplier_bill_number"] == "INV/0001"
    # The order of the GRNs does not matter, and a draft does not use up the billable quantity yet.
    b.draft(lines)
    pending = w.ok(b.submit(bill["id"]))
    assert pending["status"] == "pending"
    r = b.approve(bill["id"])
    assert r.status_code == 200, r.text
    done = b.get(bill["id"])
    assert done["status"] == "approved"
    assert entry_for(w.session, "supplier_bill", bill["id"]) is not None
    assert account_balance(w.session, "DEMO-SUPPLIERS", party_id=w.supplier) == -D("11720.50")
    assert account_balance(w.session, "DEMO-GST-SUSPENSE") == D("720.00")
    assert account_balance(w.session, "DEMO-GRNI", party_id=w.supplier) == -D("5000.00")
    # billed quantity and bill status on the receipts
    w.act_as(w.clerk)
    r1 = w.ok(w.client.get(f"{PUR}/receipts/{g1['id']}"))
    r2 = w.ok(w.client.get(f"{PUR}/receipts/{g2['id']}"))
    assert [D(x["billed_quantity"]) for x in r1["lines"]] == [100, 10] and r1["bill_status"] == "billed"
    assert [D(x["billed_quantity"]) for x in r2["lines"]] == [0, 10] and r2["bill_status"] == "part_billed"
    other = grn_approved(w)
    assert w.client.get(f"{PUR}/receipts/{other['id']}").json()["bill_status"] == "unbilled"
    # The bill clears GRNI. Goods receipts own all stock movements.
    assert (
        w.session.execute(
            text("SELECT count(*) FROM led_stock_movements WHERE source_type = 'supplier_bill'")
        ).scalar_one()
        == 0
    )
    audit = w.session.execute(
        text("SELECT action FROM plat_audit_log WHERE entity_type = 'supplier_bill' AND entity_id = :i ORDER BY id"),
        {"i": str(bill["id"])},
    ).scalars().all()  # fmt: skip
    assert audit == [
        "supplier_bill.create",
        "approval.submit",
        "supplier_bill.submit",
        "supplier_bill.approve",
        "approval.approve",
    ]


def test_edit_cancel_and_permissions(b: Bills) -> None:
    w = b.w
    g = grn_approved(w)
    bill = b.draft([goods(g["lines"][0], "50", "50")])
    body = b.body([goods(g["lines"][0], "60", "50")], supplier_bill_number="INV/0001")
    w.act_as(w.clerk)
    edited = w.ok(w.client.put(f"{PUR}/bills/{bill['id']}", json=body))
    assert D(edited["lines"][0]["quantity"]) == 60 and D(edited["bill_total"]) == 3000
    w.refused(w.client.post(f"{PUR}/bills/{bill['id']}/cancel", json={"reason": "no"}), "reason_required")
    cancelled = w.ok(w.client.post(f"{PUR}/bills/{bill['id']}/cancel", json={"reason": "Wrong supplier bill"}))
    assert cancelled["status"] == "cancelled"
    w.refused(w.client.put(f"{PUR}/bills/{bill['id']}", json=body), "not_editable")
    # a bill with no line cannot be submitted
    empty = b.draft([])
    w.refused(b.submit(empty["id"]), "no_lines")
    # yard staff cannot write; a viewer can read
    w.act_as(add_user(w.session, "yard1", roles=("yard_staff",)))
    assert w.client.post(f"{PUR}/bills", json=b.body([])).status_code == 403
    assert w.client.get(f"{PUR}/bills/{bill['id']}").status_code == 200
    w.act_as(add_user(w.session, "nobody"))
    assert w.client.get(f"{PUR}/bills").status_code == 403
    # idempotent create
    w.act_as(w.clerk)
    h = {"Idempotency-Key": "bill-1"}
    body = b.body([goods(g["lines"][0], "5", "50")])
    first = w.client.post(f"{PUR}/bills", json=body, headers=h)
    second = w.client.post(f"{PUR}/bills", json=body, headers=h)
    assert first.status_code == 201 and second.json() == first.json()
    listed = w.client.get(f"{PUR}/bills", params={"supplier_party_id": w.supplier}).json()
    assert {x["id"] for x in listed} >= {first.json()["id"], empty["id"]}


def test_total_mismatch_and_round_off_range_are_refused(b: Bills) -> None:
    w = b.w
    g = grn_approved(w)
    lines = [goods(g["lines"][0], "10", "50")]
    w.refused(b.create(lines, bill_total="501"), "total_mismatch")
    body = b.body(lines, cgst="10", sgst="10")
    body["bill_total"] = "520.01"
    w.act_as(w.clerk)
    w.refused(w.client.post(f"{PUR}/bills", json=body), "total_mismatch")
    w.refused(b.create(lines, round_off="1.01"), "round_off_range")
    w.refused(b.create(lines, round_off="-1.01"), "round_off_range")
    assert b.create(lines, round_off="-1.00").status_code == 201
    assert b.create(lines, round_off="1.00").status_code == 201
    # The same checks run again at the edit of a draft.
    bill = b.draft(lines)
    bad = b.body(lines)
    bad["bill_total"] = "1"
    w.refused(w.client.put(f"{PUR}/bills/{bill['id']}", json=bad), "total_mismatch")


def test_gst_invoice_needs_our_registration_and_the_kind_none_is_refused(b: Bills) -> None:
    w = b.w
    g = grn_approved(w)
    lines = [goods(g["lines"][0], "10", "50")]
    w.refused(b.create(lines, company_gst_registration_id=None), "company_registration")
    other = b.create(lines, company_gst_registration_id=None, supplier_document_kind="other_commercial_document")
    assert other.status_code == 201, other.text
    assert b.create(lines, supplier_document_kind="none").status_code == 422
    # a GSTIN of another party is refused
    w.act_as(w.director)
    party = w.client.post("/api/v1/parties", json={"legal_name": "Some Party", "kinds": ["supplier"]}).json()["id"]
    foreign = add_gstin(w, party, "07AAGFF2194N1Z1")
    w.refused(b.create(lines, supplier_gstin_id=foreign), "supplier_gstin")


def test_grn_rules(b: Bills) -> None:
    w = b.w
    # a GRN that is not approved
    draft = w.grn()
    w.act_as(w.clerk)
    detail = w.ok(w.client.get(f"{PUR}/receipts/{draft['id']}"))
    w.refused(b.create([goods(detail["lines"][0], "10", "50")]), "grn_not_approved")
    # a GRN of another supplier
    foreign = other_supplier_grn(w)
    w.refused(b.create([goods(foreign["lines"][0], "10", "40")]), "other_supplier")
    # a line that does not exist
    w.act_as(w.clerk)
    assert w.client.post(f"{PUR}/bills", json=b.body([goods({"id": 999999}, "1", "1")])).status_code == 404
    # a goods line needs its columns
    bad = b.body([])
    bad["lines"] = [{"kind": "goods", "quantity": "1"}]
    assert w.client.post(f"{PUR}/bills", json=bad).status_code == 422


def test_billed_quantity_above_the_limit_is_refused_and_pending_counts(b: Bills) -> None:
    w = b.w
    g = grn_approved(w)
    line = g["lines"][0]  # 100 billable
    w.refused(b.create([goods(line, "100.0001", "50")]), "over_billed")
    w.refused(b.create([goods(line, "60", "50"), goods(line, "41", "50")]), "over_billed")  # two lines, one GRN line
    # two drafts at the limit: both can be saved, the second is refused at submit
    first = b.draft([goods(line, "100", "50")])
    second = b.draft([goods(line, "100", "50")])
    w.ok(b.submit(first["id"]))
    w.refused(b.submit(second["id"]), "over_billed")
    # a pending bill counts at save, too
    w.refused(b.create([goods(line, "1", "50")]), "over_billed")
    # a returned bill gives the quantity back
    w.decide("supplier_bill", first["id"], "return", reason="Check the bill again")
    w.ok(b.submit(second["id"]))
    w.act_as(w.clerk)
    assert w.client.get(f"{PUR}/bills/{first['id']}").json()["status"] == "returned"
    w.refused(b.submit(first["id"]), "over_billed")
    # a lower quantity is allowed
    low = b.draft([goods(g["lines"][1], "4", "300")])
    w.ok(b.submit(low["id"]))


def test_charge_lines(b: Bills) -> None:
    w = b.w
    g = grn_approved(w, supplier_charge_trip(w))
    charges = charges_of(w, g["id"])
    own = next(i for i, payee in charges.items() if payee == w.supplier)
    foreign = next(i for i, payee in charges.items() if payee != w.supplier)
    w.refused(b.create([charge(foreign, "100")]), "charge_payee")
    w.refused(b.create([charge(own, "100.01")]), "over_charge")
    # a part of the charge is allowed; the difference shows the part
    bill = b.draft([goods(g["lines"][0], "100", "50"), charge(own, "60")])
    line = bill["lines"][1]
    assert line["kind"] == "charge" and D(line["amount"]) == 60 and D(line["difference"]) == -40
    w.ok(b.submit(bill["id"]))
    w.refused(b.create([charge(own, "50")]), "over_charge")  # 60 pending + 50 > 100
    assert b.create([charge(own, "40")]).status_code == 201
    assert w.decide("supplier_bill", bill["id"]).status_code == 200


def test_duplicate_supplier_bill_number(b: Bills) -> None:
    w = b.w
    g = grn_approved(w)
    lines = [goods(g["lines"][0], "10", "50")]
    first = b.draft(lines, supplier_bill_number="Inv-9  A/2")
    w.refused(b.create(lines, supplier_bill_number=" INV-9 a/2 "), "duplicate_bill_number")
    assert b.create(lines, supplier_bill_number="INV-9 A-2").status_code == 201  # "/" and "-" are not the same
    # another financial year is allowed (the supplier date decides)
    again = b.create(lines, supplier_bill_number="INV-9 A/2", supplier_bill_date=OLD_DATE)
    assert again.status_code == 201, again.text
    # a cancelled bill frees the number
    w.act_as(w.clerk)
    w.ok(w.client.post(f"{PUR}/bills/{first['id']}/cancel", json={"reason": "Entered twice"}))
    assert b.create(lines, supplier_bill_number="inv-9 a/2").status_code == 201
    # no supplier GSTIN is another key than a GSTIN
    other = b.create(
        lines,
        supplier_bill_number="INV-9 A/2",
        supplier_gstin_id=None,
        supplier_document_kind="other_commercial_document",
        company_gst_registration_id=None,
    )
    assert other.status_code == 201, other.text


def test_flags_need_an_override_reason(b: Bills) -> None:
    w = b.w
    g = grn_approved(w)
    # rate_difference
    bill = b.draft([goods(g["lines"][0], "10", "55")])
    assert bill["flag"] == "rate_difference"
    assert D(bill["lines"][0]["difference"]) == 50 and D(bill["lines"][0]["grn_rate"]) == 50
    w.ok(b.submit(bill["id"]))
    r = b.approve(bill["id"])
    assert r.status_code == 422 and r.json()["code"] == "override_reason"
    r = b.approve(bill["id"], override_reason="Supplier raised the rate")
    assert r.status_code == 422 and r.json()["code"] == "bill_difference"
    assert w.decide("supplier_bill", bill["id"], "return", reason="Check the rate").status_code == 200
    # a bill at the GRN rate has no flag and needs no reason
    clean = b.pending([goods(g["lines"][0], "10", "50")])
    assert clean["flag"] == ""
    assert b.approve(clean["id"]).status_code == 200


def test_tax_split_check_is_only_a_warning(b: Bills) -> None:
    w = b.w
    g = grn_approved(w)
    lines = [goods(g["lines"][0], "10", "50")]
    cases: list[tuple[dict[str, Any], str]] = [
        ({"cgst": "9", "sgst": "9"}, ""),
        ({"igst": "18"}, ""),
        ({"igst": "18", "cgst": "9"}, "tax_split_check"),
        ({"cgst": "9", "sgst": "8"}, "tax_split_check"),
        ({"supplier_gstin_id": None}, "tax_split_check"),
        (
            {"supplier_document_kind": "other_commercial_document", "company_gst_registration_id": None},
            "",
        ),
        (
            {
                "supplier_document_kind": "other_commercial_document",
                "company_gst_registration_id": None,
                "igst": "5",
            },
            "tax_split_check",
        ),
    ]
    for day, (extra, expected) in enumerate(cases, start=1):
        # another supplier date for each case, so that no case is a twin of another
        bill = b.draft(lines, supplier_bill_date=f"2026-11-{day:02d}", **extra)
        assert bill["flag"] == expected, (extra, bill["flag"])
        # The values are stored as typed, whatever the flag.
        assert D(bill["igst"]) == D(extra.get("igst", "0")) and D(bill["cgst"]) == D(extra.get("cgst", "0"))
    # The warning needs an override reason at approval.
    bill = b.pending(lines, igst="18", cgst="9")
    r = b.approve(bill["id"])
    assert r.status_code == 422 and "tax_split_check" in r.json()["message"]
    assert b.approve(bill["id"], override_reason="Supplier invoice checked by the CA").status_code == 200


def test_possible_duplicate_flag(b: Bills) -> None:
    w = b.w
    g = grn_approved(w)
    lines = [goods(g["lines"][0], "10", "50")]
    first = b.draft(lines)
    assert first["flag"] == ""
    second = b.draft(lines)  # same total and supplier date, another number
    assert second["flag"] == "possible_duplicate"
    assert b.get(first["id"])["flag"] == "possible_duplicate"
    # another supplier date, or another total, is not a twin
    assert b.draft(lines, supplier_bill_date=OLD_DATE)["flag"] == ""
    assert b.draft([goods(g["lines"][0], "11", "50")])["flag"] == ""
    # a cancelled twin does not count
    w.act_as(w.clerk)
    w.ok(w.client.post(f"{PUR}/bills/{second['id']}/cancel", json={"reason": "Entered twice"}))
    assert b.get(first["id"])["flag"] == ""


def test_quantity_short_and_open_claim_are_information_not_flags(b: Bills) -> None:
    w = b.w
    trip = w.trip()
    lines = w.body(trip)["lines"]
    lines[0].update(qty_accepted="90", claim_party="supplier")  # 100 declared, 8 abnormal loss
    g = grn_approved(w, trip, lines=lines)
    assert D(g["lines"][0]["base_quantity"]) == 100
    claim = w.client.get(f"{PUR}/claims").json()[0]
    bill = b.draft([goods(g["lines"][0], "90", "50"), goods(g["lines"][1], "10", "300")])
    first, second = bill["lines"]
    assert D(first["billable_quantity"]) == 100 and D(first["quantity_short"]) == 10
    assert D(first["open_claim_quantity"]) == 8 and D(first["open_claim_value"]) == D(claim["amount"])
    assert D(second["quantity_short"]) == 0 and second["open_claim_quantity"] is None
    assert bill["flag"] == ""
    w.ok(b.submit(bill["id"]))
    summary = w.client.get(f"{APPROVALS}/{w.request_id('supplier_bill', bill['id'])}").json()
    labels = [f["label"] for f in summary["summary"]["facts"]]
    assert any(x.startswith("Quantity short") for x in labels) and any(x.startswith("Open claims") for x in labels)
    r = b.approve(bill["id"])  # no flag: no override reason needed
    assert r.status_code == 200, r.text
    w.act_as(w.clerk)
    after = w.client.get(f"{PUR}/claims/{claim['id']}").json()
    assert after["status"] == "open" and D(after["open_balance"]) == D(claim["amount"])  # the bill leaves the claim


def test_scope_of_a_yard_limited_user(b: Bills) -> None:
    w = b.w
    g = grn_approved(w)
    bill = b.draft([goods(g["lines"][0], "10", "50")])
    empty = b.draft([])
    w.act_as(w.director)
    other_yard = w.client.post(
        "/api/v1/inventory/locations", json={"code": "YB", "name": "Yard B", "kind": "yard"}
    ).json()
    limited = add_user(w.session, "yard_b_clerk", roles=("accountant",))
    w.session.execute(
        text("INSERT INTO inv_user_locations (user_id, location_id) VALUES (:u, :l)"),
        {"u": limited.id, "l": other_yard["id"]},
    )
    w.act_as(limited)
    assert w.client.get(f"{PUR}/bills/{bill['id']}").status_code == 404
    assert w.client.get(f"{PUR}/bills/{empty['id']}").status_code == 404  # a draft with no lines: its creator only
    assert w.client.get(f"{PUR}/bills").json() == []
    assert w.client.post(f"{PUR}/bills/{bill['id']}/submit").status_code == 404
    # the limited user cannot bill a GRN of another yard (it is "not found"), and does not see it as billable
    assert w.client.post(f"{PUR}/bills", json=b.body([goods(g["lines"][0], "1", "50")])).status_code == 404
    billable = w.ok(w.client.get(f"{PUR}/bills/billable", params={"supplier_party_id": w.supplier}))
    assert billable["lines"] == [] and billable["charges"] == []
    # a user of the yard of the GRN sees it, and the unrestricted creator sees both
    here = add_user(w.session, "yard_a_clerk", roles=("accountant",))
    w.session.execute(
        text("INSERT INTO inv_user_locations (user_id, location_id) VALUES (:u, :l)"), {"u": here.id, "l": w.yard}
    )
    w.act_as(here)
    assert w.client.get(f"{PUR}/bills/{bill['id']}").status_code == 200
    assert w.client.get(f"{PUR}/bills/{empty['id']}").status_code == 404
    assert [x["id"] for x in w.client.get(f"{PUR}/bills").json()] == [bill["id"]]
    w.act_as(w.clerk)
    assert {x["id"] for x in w.client.get(f"{PUR}/bills").json()} == {bill["id"], empty["id"]}


def test_a_bill_of_two_yards_needs_an_unrestricted_approver(b: Bills) -> None:
    w = b.w
    g1 = grn_approved(w)
    w.act_as(w.director)
    yard_b = w.client.post("/api/v1/inventory/locations", json={"code": "YB", "name": "Yard B", "kind": "yard"}).json()
    w.act_as(w.clerk)
    order_body = {
        "supplier_party_id": w.supplier,
        "order_date": TODAY,
        "destination_kind": "yard",
        "location_id": yard_b["id"],
        "lines": [
            {
                "variant_id": w.aac,
                "quantity": "10",
                "rate": "50",
                "freight_inclusion": "separate",
                "unloading_inclusion": "separate",
                "other_inclusion": "separate",
            }
        ],
    }
    order = w.ok(w.client.post(f"{PUR}/orders", json=order_body), 201)
    w.client.post(f"{PUR}/orders/{order['id']}/submit")
    assert w.decide("purchase_order", order["id"]).status_code == 200
    w.act_as(w.clerk)
    order_line = w.client.get(f"{PUR}/orders/{order['id']}").json()["lines"][0]["id"]
    trip = w.trip(lines=[{"variant_id": w.aac, "dispatched_quantity": "10"}], charges=[])
    body = {
        "trip_id": trip["id"],
        "receipt_date": TODAY,
        "lines": [{"trip_line_id": trip["lines"][0]["id"], "order_line_id": order_line, "qty_accepted": "10"}],
    }
    w.act_as(w.clerk)
    g2 = w.ok(w.client.post(f"{PUR}/receipts", json=body), 201)
    w.submit(g2["id"])
    assert w.decide("goods_receipt", g2["id"], override_reason="Checked at the yard").status_code == 200
    w.act_as(w.clerk)
    g2 = w.ok(w.client.get(f"{PUR}/receipts/{g2['id']}"))
    two = b.pending([goods(g1["lines"][0], "10", "50"), goods(g2["lines"][0], "10", "50")])
    one = b.pending([goods(g1["lines"][0], "5", "50")], supplier_bill_date=OLD_DATE)
    rid = w.request_id("supplier_bill", two["id"])
    # the request has no location; the single-yard bill has the yard
    w.act_as(w.director)
    requests = {r["document_id"]: r for r in w.client.get(APPROVALS, params={"document_type": "supplier_bill"}).json()}
    assert requests[two["id"]]["location_id"] is None and requests[one["id"]]["location_id"] == w.yard
    # an approver who works at one yard only
    limited = add_user(w.session, "yard_a_director", roles=("director",))
    w.session.execute(
        text("INSERT INTO inv_user_locations (user_id, location_id) VALUES (:u, :l)"), {"u": limited.id, "l": w.yard}
    )
    w.act_as(limited)
    # the limited approver cannot see, approve, return, or reject the bill of two yards
    listed = {r["document_id"] for r in w.client.get(APPROVALS, params={"document_type": "supplier_bill"}).json()}
    assert two["id"] not in listed and one["id"] in listed
    assert w.client.get(f"{APPROVALS}/{rid}").status_code == 404
    assert w.client.post(f"{APPROVALS}/{rid}/approve", json={}).status_code == 404
    assert w.client.post(f"{APPROVALS}/{rid}/return", json={"reason": "Wrong yard"}).status_code == 404
    assert w.client.post(f"{APPROVALS}/{rid}/reject", json={"reason": "Wrong yard"}).status_code == 404
    assert w.client.post(f"{APPROVALS}/{w.request_id('supplier_bill', one['id'])}/approve", json={}).status_code == 200
    w.act_as(w.director)
    assert w.client.post(f"{APPROVALS}/{rid}/approve", json={}).status_code == 200
    assert b.get(two["id"])["status"] == "approved"


def test_bill_date_period_is_checked_but_the_supplier_date_is_not(b: Bills) -> None:
    w = b.w
    g = grn_approved(w)
    lines = [goods(g["lines"][0], "10", "50")]
    w.act_as(w.director)
    years = w.client.get(f"{PLAT}/financial-years").json()
    periods = [p for y in years for p in y["periods"] if p["start_date"] <= "2026-05-10" <= p["end_date"]]
    assert len(periods) == 1
    w.ok(w.client.post(f"{PLAT}/periods/{periods[0]['id']}/close"))
    bill = b.draft(lines, bill_date="2026-05-10")
    w.refused(b.submit(bill["id"]), "period_closed")
    # an old supplier date is fine: it has no period check
    old = b.draft(lines, supplier_bill_date=OLD_DATE)
    assert old["supplier_bill_date"] == OLD_DATE and old["bill_date"] == business_today().isoformat()
    w.ok(b.submit(old["id"]))
    assert b.approve(old["id"]).status_code == 200
    # a supplier bill date before the GRN date is allowed (the old date above was before the GRN)


def test_billable_endpoint(b: Bills) -> None:
    w = b.w
    g = grn_approved(w, supplier_charge_trip(w))
    other_supplier_grn(w)
    own = next(i for i, payee in charges_of(w, g["id"]).items() if payee == w.supplier)
    w.act_as(w.clerk)
    url = f"{PUR}/bills/billable"
    first = w.ok(w.client.get(url, params={"supplier_party_id": w.supplier}))
    assert [D(x["billable_quantity"]) for x in first["lines"]] == [100, 10]  # only this supplier's GRN
    assert D(first["lines"][0]["grn_rate"]) == 50 and first["lines"][0]["receipt_number"] == g["number"]
    assert [(x["receipt_charge_id"], D(x["unbilled_amount"])) for x in first["charges"]] == [(own, D(100))]
    pending = b.pending([goods(g["lines"][0], "40", "50"), goods(g["lines"][1], "10", "300"), charge(own, "30")])
    second = w.ok(w.client.get(url, params={"supplier_party_id": w.supplier}))
    assert [(x["receipt_line_id"], D(x["billable_quantity"]), D(x["billed_quantity"])) for x in second["lines"]] == [
        (g["lines"][0]["id"], D(60), D(40))
    ]
    assert [(D(x["billed_amount"]), D(x["unbilled_amount"])) for x in second["charges"]] == [(D(30), D(70))]
    # a cancelled or returned bill gives back its share
    w.decide("supplier_bill", pending["id"], "return", reason="Check the bill again")
    third = w.ok(w.client.get(url, params={"supplier_party_id": w.supplier}))
    assert [D(x["billable_quantity"]) for x in third["lines"]] == [100, 10]
    assert w.client.get(url).status_code == 422  # the supplier is needed
