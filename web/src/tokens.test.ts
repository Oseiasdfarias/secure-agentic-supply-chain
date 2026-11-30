import { describe, expect, it } from "vitest";
import { split } from "./tokens";

describe("split", () => {
  it("separates text and pseudonym tokens", () => {
    expect(split("Pedido de <PERSON_1>, CPF <CPF_2>.")).toEqual([
      { kind: "text", text: "Pedido de " },
      { kind: "token", token: "<PERSON_1>", type: "PERSON" },
      { kind: "text", text: ", CPF " },
      { kind: "token", token: "<CPF_2>", type: "CPF" },
      { kind: "text", text: "." },
    ]);
  });
  it("keeps markup as plain text (rendered with textContent, never as HTML)", () => {
    expect(split("<img src=x onerror=alert(1)>")).toEqual([{ kind: "text", text: "<img src=x onerror=alert(1)>" }]);
  });
});
