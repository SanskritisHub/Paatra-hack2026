import pino from "pino";
export const log = pino({ enabled: process.env.NODE_ENV !== "test" });
