/** Stands in for the map library where there is no browser. It records what the page draws. */
type Handler = (event: unknown) => void;
type Point = [number, number];

export class Map {
  readonly options: { style: { layers: { id: string }[] }; center: Point };
  readonly layers: string[];
  readonly data: Record<string, { features?: unknown[]; geometry?: { coordinates: Point[] } }> = {};
  readonly touchZoomRotate = { disableRotation() {} };
  readonly #handlers: Record<string, Handler[]> = {};

  constructor(options: Map["options"]) {
    this.options = options;
    this.layers = options.style.layers.map((layer) => layer.id);
    setTimeout(() => this.fire("load", {}));
  }
  on(event: string, handler: Handler) { (this.#handlers[event] ??= []).push(handler); }
  once(event: string, handler: Handler) { this.on(event, handler); }
  fire(event: string, value: unknown) { for (const handler of this.#handlers[event] ?? []) handler(value); }
  addControl() {}
  addSource(id: string, source: { data: Map["data"][string] }) { this.data[id] = source.data; }
  getSource(id: string) { return { setData: (data: Map["data"][string]) => { this.data[id] = data; } }; }
  addLayer(layer: { id: string }, before: string) {
    if (!this.layers.includes(before)) throw new Error(`no layer ${before}`);
    this.layers.splice(this.layers.indexOf(before), 0, layer.id);
  }
  fitBounds() {}
  easeTo() {}
  resize() {}
}
export class Marker {
  setLngLat() { return this; }
  addTo() { return this; }
  remove() {}
}
export class LngLatBounds { extend() { return this; } }
export class AttributionControl {}
export class NavigationControl {}
export class ScaleControl {}
