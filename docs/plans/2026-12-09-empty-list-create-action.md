# Plan: the create button on an empty list

## Problem

On a list screen with no records, the screen shows "No … yet." in the centre and the "New …" button only on the top right. The user must look for the button far from the message.

## Rule

| List state | Header button | Centre |
|---|---|---|
| No records, no search, no filter | Hidden | Empty message and the primary "New …" button |
| Records shown | Shown | Nothing |
| Search or filter gives no results, records exist | Shown | "No results" message, no button |
| The user cannot create | Hidden | Empty message, no button |

## Change

1. `frontend/src/components/erp/create-action.tsx`: `createActionSlots()` gets the permission, the "no records" state, and the button. It returns the button for the header slot or for the empty slot.
2. `DataTable` gets an optional `emptyAction` prop. It shows the action below the empty message.
3. Use the helper on Parties, Catalog (Items, Products), Purchase orders, Goods receipts, Supplier bills, Trips, Transfers, and Adjustments. Claims has no create button. Settings lists create in a form below the list, so they do not change.
4. A unit test covers the helper and the `DataTable` empty slot.

"No records" means: the list loaded, it is empty, and no search or server filter is active. On the document screens the group tabs filter in the browser over the full list, so the total list length is the check.
