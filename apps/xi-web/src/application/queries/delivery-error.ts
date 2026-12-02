export class UnconfirmedDelivery extends Error {
  constructor() {
    super('Delivery could not be confirmed. Retry to check the original submission.')
  }
}
