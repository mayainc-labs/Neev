import type { TourStep } from "./use-tour";

/** The steps of each guided tour. The targets are `data-tour` attributes on the screens. */
export const RECEIPT_TOUR: TourStep[] = [
  {
    target: "receipt-trip",
    title: "The truck trip",
    text: "A goods receipt is for one trip. The trip gives the vehicle, the load, and the freight.",
  },
  {
    target: "receipt-document",
    title: "Date and supplier document",
    text: "Enter the receipt date and the challan or invoice that came with the truck.",
  },
  {
    target: "receipt-items",
    title: "Items received",
    text: 'Each line is one item of the trip. Link it to its purchase order line. "All received" copies the dispatched quantities.',
  },
  {
    target: "receipt-counts",
    title: "Accepted and damaged",
    text: "Enter what you accept and what is broken. Neev makes a claim for the damage and calculates the landed cost.",
  },
  {
    target: "receipt-actions",
    title: "Save and submit",
    text: "Save keeps a draft. Submit sends the receipt for approval. The stock goes into the yard only after approval.",
  },
];

export const TRIP_TOUR: TourStep[] = [
  {
    target: "trip-kind",
    title: "Kind of trip",
    text: "Purchase brings goods to our yard. Direct goes from the supplier to a site. Transfer moves stock between yards. Return brings a refused load back.",
  },
  {
    target: "trip-vehicle",
    title: "Transporter, vehicle, and driver",
    text: "Choose a saved vehicle and driver, or type a new one.",
  },
  {
    target: "trip-lines",
    title: "The load",
    text: "Add each item and the quantity that the truck carries.",
  },
  {
    target: "trip-charges",
    title: "Charges",
    text: 'Add freight, unloading labour, and other costs. "Share by" decides how each charge goes into the cost of the items.',
  },
  {
    target: "trip-save",
    title: "Save the trip",
    text: "Make the trip before the goods receipt. The receipt then takes its load and charges.",
  },
];

export const APPROVALS_TOUR: TourStep[] = [
  {
    target: "approvals-queue",
    title: "Documents that wait for you",
    text: "Orders, receipts, bills, transfers, and adjustments come here when someone submits them.",
  },
  {
    target: "approvals-tabs",
    title: "Kinds of document",
    text: "Show one kind of document at a time, or all of them.",
  },
  {
    target: "approvals-select",
    title: "Approve several together",
    text: "Tick the documents, then approve them in one step.",
  },
  {
    target: "approvals-detail",
    title: "Open a document",
    text: "Click a row to see the document. Approve it, return it to the maker with a reason, or reject it.",
  },
];

export const TRANSFER_TOUR: TourStep[] = [
  {
    target: "transfer-trip",
    title: "A load that came back",
    text: 'For a load that a customer refused, choose its return trip. "Fill from trip" fills the places, items, and lots.',
  },
  {
    target: "transfer-places",
    title: "From and to",
    text: 'The stock leaves the first place and goes to the second. For a move between yards, leave "From trip" empty.',
  },
  {
    target: "transfer-lines",
    title: "Items and quantities",
    text: 'Add each item and its quantity. Stock that leaves "In transit" also needs its lot.',
  },
  {
    target: "transfer-save",
    title: "Save and submit",
    text: "Save makes a draft. Submit it for approval. The stock moves only after approval.",
  },
];
