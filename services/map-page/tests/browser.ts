/** Starts a browser without a window. Run directly, it only says whether one can start. */
import { type Browser, chromium } from "playwright-core";

// Draws WebGL with the processor, because a test machine has no graphics card.
const args = ["--enable-unsafe-swiftshader", "--use-angle=swiftshader"];

export async function launchBrowser(): Promise<Browser> {
  try {
    return await chromium.launch({ channel: "chrome", args });
  } catch (installed) {
    try {
      return await chromium.launch({ args });
    } catch {
      throw installed;
    }
  }
}

if (import.meta.main) {
  try {
    await (await launchBrowser()).close();
  } catch (error) {
    console.log((error as Error).message.split("\n")[0]);
    process.exitCode = 1;
  }
}
