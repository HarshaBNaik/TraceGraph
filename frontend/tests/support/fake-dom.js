export class FakeClassList {
  constructor() {
    this.values = new Set();
  }

  add(value) {
    this.values.add(value);
  }

  remove(value) {
    this.values.delete(value);
  }

  contains(value) {
    return this.values.has(value);
  }

  toggle(value, force) {
    const shouldAdd = force === undefined ? !this.values.has(value) : force;
    if (shouldAdd) {
      this.values.add(value);
    } else {
      this.values.delete(value);
    }
    return shouldAdd;
  }
}

export class FakeElement {
  constructor(id = "") {
    this.id = id;
    this.dataset = {};
    this.classList = new FakeClassList();
    this.listeners = new Map();
    this.attributes = new Map();
    this.innerHTML = "";
    this.textContent = "";
    this.value = "";
    this.files = [];
    this.checked = false;
    this.disabled = false;
    this.isConnected = true;
    this.open = false;
  }

  addEventListener(type, listener) {
    const listeners = this.listeners.get(type) || [];
    listeners.push(listener);
    this.listeners.set(type, listeners);
  }

  removeEventListener(type, listener) {
    const listeners = this.listeners.get(type) || [];
    this.listeners.set(type, listeners.filter((item) => item !== listener));
  }

  closest(selector) {
    return selector === "[data-action]" && this.dataset.action ? this : null;
  }

  setAttribute(name, value) {
    this.attributes.set(name, String(value));
  }

  getAttribute(name) {
    return this.attributes.get(name) ?? null;
  }

  removeAttribute(name) {
    this.attributes.delete(name);
  }

  setCustomValidity(message) {
    this.validationMessage = message;
  }

  reportValidity() {
    return true;
  }

  focus() {}

  showModal() {
    this.open = true;
  }

  close() {
    this.open = false;
  }

  reset() {
    this.resetCount = (this.resetCount || 0) + 1;
  }

  querySelector(selector) {
    return this.selectors?.get(selector) || null;
  }

  append(child) {
    this.children = this.children || [];
    this.children.push(child);
  }

  remove() {
    this.isConnected = false;
  }
}

export class FakeContainer extends FakeElement {
  constructor(selectors = new Map()) {
    super("page-container");
    this.selectors = selectors;
  }

  async emit(type, target) {
    const event = {
      target,
      preventDefault() {
        this.defaultPrevented = true;
      },
    };
    for (const listener of this.listeners.get(type) || []) {
      await listener(event);
    }
    return event;
  }
}

export class FakeWindow {
  constructor() {
    this.listeners = new Map();
  }

  addEventListener(type, listener) {
    const listeners = this.listeners.get(type) || [];
    listeners.push(listener);
    this.listeners.set(type, listeners);
  }

  removeEventListener(type, listener) {
    const listeners = this.listeners.get(type) || [];
    this.listeners.set(type, listeners.filter((item) => item !== listener));
  }

  dispatchEvent(event) {
    for (const listener of this.listeners.get(event.type) || []) {
      listener(event);
    }
    return true;
  }

  setTimeout() {
    return 1;
  }
}

export class FakeDocument {
  constructor() {
    this.elements = new Map();
  }

  querySelector() {
    return null;
  }

  getElementById(id) {
    return this.elements.get(id) || null;
  }

  createElement() {
    return new FakeElement();
  }

  setElements(elements) {
    this.elements = new Map(Object.entries(elements));
    for (const [id, element] of this.elements) {
      element.id ||= id;
    }
  }
}

export class FakeCustomEvent {
  constructor(type, options = {}) {
    this.type = type;
    this.detail = options.detail;
  }
}

export async function waitFor(assertion, message = "Expected condition was not reached.") {
  for (let attempt = 0; attempt < 50; attempt += 1) {
    if (assertion()) {
      return;
    }
    await new Promise((resolve) => setTimeout(resolve, 0));
  }
  throw new Error(message);
}
