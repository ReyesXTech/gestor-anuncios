// Global reactive-ish state. Simple subscribe/notify, no framework.

const listeners = new Set();

const state = {
  baseCurrency: "USD",
  userPhone: "+53",
  config: {
    max_images: 20,
    max_image_mb: 5,
    user_phone: "+53",
    supported_currencies: ["CUP", "USD", "MLC", "EUR"],
    supported_payment_methods: ["transfer", "cup_cash", "usd_cash", "mlc"],
  },
  rates: {},
  ratesRaw: [],
  missingRates: [],
  providers: [],
  categories: [],
  facebookPages: [],
  user: null,
  tenant: null,
  workspaces: [],
  role: null,
  activeView: "listings",
  listingsFilters: {
    q: "",
    price_op: "",
    price_val: "",
    profit_op: "",
    profit_val: "",
    providerIds: [],
    includeOrphans: false,
    categoryIds: [],
    includeUncategorized: false,
    paymentMethods: [],
    currency: "",
    isActive: null,
    order: "default",
    _lastBase: "USD",
  },
};

export function getState() {
  return state;
}

export function setState(patch) {
  Object.assign(state, patch);
  listeners.forEach((fn) => {
    try {
      fn(state);
    } catch (e) {
      console.error("[state] listener error", e);
    }
  });
}

export function subscribe(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}
