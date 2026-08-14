# Code Taste

This document captures coding taste learned from review, generalized beyond one file or one language.

## Prefer The Fewest Moving Parts

Good code has fewer independent pieces of state, fewer branches, and fewer helper names to keep in sync.

- Keep the source object when it is already the right abstraction.
- Derive local values close to where they are used.
- Do not split state into many globals just to make access slightly shorter.
- Remove a helper when the call site is clearer without it.

Example:

```js
const billing = ref({
  currentPlan: null,
  planRows: []
})
```

This is better than separately tracking `currentPlanId`, `autoRenew`, and other copied fields when they already exist on `currentPlan`.

## Respect Ownership Boundaries

Each layer should own the decisions it is responsible for.

- If the backend owns a business rule, do not duplicate that rule in the UI.
- If the database has the semantic field, use it instead of guessing from names or IDs.
- If a UI component library has a prop for a state, prefer that over hand-written styling.

Example: the UI may disable a button for a clearly unsupported action, but the backend should still own whether a billing request becomes checkout, portal, modification, or rejection.

## Keep Mock Data Out Of Normal Flow

Mock data should have the same shape as normal data. It must not add mock-only fields, request adapters, handlers, or branches that make production code harder to understand.

- Define complete mock and normal states separately.
- Select one state at the debug boundary instead of adding conditionals to individual fields.
- Keep normal fetch and mutation handlers focused exclusively on the normal flow.
- Do not simulate interactive backend behavior for a static layout preview unless that interaction is explicitly under test.

Prefer clear separation, even when it repeats a small state shape:

```js
let dialog

if (isLayoutDebug) {
  dialog = reactive({
    visible: false,
    connection: mockConnection,
    loading: false
  })
} else {
  dialog = reactive({
    visible: false,
    connection: {},
    loading: false
  })
}
```

Avoid mixing both modes inside one object or leaking mock behavior into normal handlers:

```js
const dialog = reactive({
  connection: isLayoutDebug ? mockConnection : {},
  readOnly: isLayoutDebug
})
```

## Name Things By What They Are

Names should reveal the actual shape and layer of a value.

- A localized UI object rendered in a pricing grid is a `card`.
- A database record from `BillingPlans` is a `planRow` or `billingPlan`.
- A currently active subscription can be called `currentPlan` if that is how the product UI presents it.
- Avoid vague names that are only technically correct but hide the layer boundary.

Bad naming creates bad structure. If a name is hard to choose, the abstraction may be wrong.

## Do Not Add Thin Abstractions

An abstraction should reduce complexity. If it only wraps one expression, it often adds more to remember than it removes.

Avoid helpers like:

```js
const isCurrentPlan = (name) => currentPlanId.value === planIdFor(name)
```

Inline it unless the helper is reused enough or carries a real domain concept.

## Keep Related Logic Together

Readers should not have to jump around the file to understand one feature.

- Put state, derived values, fetches, and handlers for the same feature in one section.
- Put per-item state in the loop or computed list that creates those items.
- Use section comments in large files, but only to group real responsibilities.

Useful section shape:

```js
/* --------------------------------------------------------------------------
 * Billing / pricing
 * -------------------------------------------------------------------------- */
```

Do not place billing state next to chart code, or navigation helpers inside billing code.

## Compute Item State In The Item List

When rendering a list of buttons/cards/rows, compute each item’s display state in the list construction instead of scattering small helper functions.

Prefer enriching each item once:

```js
return cards.map((card) => ({
  ...card,
  disabled,
  buttonLabel,
  severity
}))
```

Over spreading the same decision across helpers like `isDisabled()`, `buttonLabelFor()`, and `severityFor()` when those helpers only exist for that one loop.

## Be Practical About Failure Handling

Handle common operational failures clearly:

- unauthenticated or unauthorized responses
- non-OK HTTP responses
- network exceptions

Do not add defensive branches for imagined backend glitches unless there is an observed case or the UI truly needs to recover from it.

## Prefer Existing Primitives

Use the primitives already provided by the framework, component library, or domain model.

- Use component props before custom CSS.
- Use database fields before parsing names.
- Use returned API objects before creating mirror state.

This keeps code smaller and makes intent easier to check.
