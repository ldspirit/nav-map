/** Stands in for the map library where there is no browser. It records what the page draws. */
type Handler = (event: unknown) => void;
type Collection = { features: { properties: Record<string, unknown>; geometry: { coordinates: unknown } }[] };

export class Map {
  readonly options: { style: { layers: { id: string }[] } };
  readonly layers: string[];
  readonly data: Record<string, Collection> = {};
  readonly filters: Record<string, unknown> = {};
  readonly touchZoomRotate = { disableRotation() {} };
  view: unknown;
  readonly #handlers: Record<string, Handler> = {};

  constructor(options: Map["options"]) {
    this.options = options;
    this.layers = options.style.layers.map((layer) => layer.id);
    setTimeout(() => this.#handlers["load"]?.({}));
  }
  on(event: string, layer: string | Handler, handler?: Handler) {
    this.#handlers[typeof layer === "string" ? `${event} ${layer}` : event] = handler ?? (layer as Handler);
  }
  click(layer: string, index: number) { this.#handlers[`click ${layer}`]!({ features: [{ properties: { index } }] }); }
  addControl() {}
  addSource(id: string, source: { data: Collection }) { this.data[id] = source.data; }
  getSource(id: string) { return { setData: (data: Collection) => { this.data[id] = data; } }; }
  addLayer(layer: { id: string }, before: string) {
    if (!this.layers.includes(before)) throw new Error(`no layer ${before}`);
    this.layers.splice(this.layers.indexOf(before), 0, layer.id);
  }
  setFilter(layer: string, filter: unknown) {
    if (!this.layers.includes(layer)) throw new Error(`no layer ${layer}`);
    this.filters[layer] = filter;
  }
  jumpTo(view: unknown) { this.view = view; }
}
export class AttributionControl {}
export class NavigationControl {}
export class ScaleControl {}
