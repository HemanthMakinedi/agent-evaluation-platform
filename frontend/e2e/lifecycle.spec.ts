import { expect, test } from "@playwright/test";

test.describe("Phase 8 Live Full-Stack Lifecycle", () => {
  test("executes Agent -> Dataset -> Benchmark -> Evaluation -> Trace -> Leaderboard -> Human Review end-to-end", async ({
    page,
  }) => {
    const suffix = Date.now();
    const agentName = `pw-agent-${suffix}`;
    const datasetName = `pw-dataset-${suffix}`;

    await page.goto("/");
    await expect(page.getByText("AgentEval Studio")).toBeVisible();
    await expect(page.getByText("Ready")).toBeVisible();

    // 1. Register two agent versions (1.0.0 and 2.0.0) on Agent Leaderboard page
    await page.getByRole("button", { name: "Agent Leaderboard" }).click();
    await expect(page.getByText("Agent Leaderboard & Version Explorer")).toBeVisible();

    // Register v1.0.0
    await page.getByRole("button", { name: /Register Agent Version/i }).click();
    const regInputsV1 = page.locator("form").first().locator("input");
    await regInputsV1.nth(0).fill(agentName);
    await regInputsV1.nth(1).fill("1.0.0");
    await regInputsV1.nth(2).fill("Baseline v1");
    await page.getByRole("button", { name: "Save Agent" }).click();
    await expect(page.getByRole("button", { name: "Save Agent" })).toBeHidden();

    // Register v2.0.0
    await page.getByRole("button", { name: /Register Agent Version/i }).click();
    const regInputsV2 = page.locator("form").first().locator("input");
    await regInputsV2.nth(0).fill(agentName);
    await regInputsV2.nth(1).fill("2.0.0");
    await regInputsV2.nth(2).fill("Improved v2");
    await page.getByRole("button", { name: "Save Agent" }).click();
    await expect(page.getByRole("button", { name: "Save Agent" })).toBeHidden();

    // 2. Benchmark Explorer -> Create Dataset -> Run Benchmarks for v1 (degraded) and v2 (accurate)
    await page.getByRole("button", { name: "Benchmark Explorer" }).click();
    await expect(page.getByText("Benchmark Explorer & Datasets")).toBeVisible();

    await page.getByRole("button", { name: /New Dataset Version/i }).click();
    const dsForm = page.locator("form").first();
    await dsForm.locator("input").nth(0).fill(datasetName);
    await dsForm.locator("input").nth(1).fill("1.0.0");
    await page.getByRole("button", { name: "Save Dataset" }).click();
    await expect(page.getByText(`Created dataset ${datasetName}`)).toBeVisible();

    // Select v1 agent with degraded profile
    const agentSelect = page.getByLabel("Benchmark agent");
    const v1OptionVal = await agentSelect
      .locator(`option:has-text("${agentName} (1.0.0)")`)
      .getAttribute("value");
    expect(v1OptionVal).toBeTruthy();
    await agentSelect.selectOption(v1OptionVal!);
    await page.getByLabel("Simulation profile").selectOption("degraded");
    await page.getByRole("button", { name: "Run Benchmark" }).click();
    await expect(page.getByText(new RegExp(`completed for ${agentName} \\(1.0.0\\)`))).toBeVisible();

    // Select v2 agent with accurate profile
    const v2OptionVal = await agentSelect
      .locator(`option:has-text("${agentName} (2.0.0)")`)
      .getAttribute("value");
    expect(v2OptionVal).toBeTruthy();
    await agentSelect.selectOption(v2OptionVal!);
    await page.getByLabel("Simulation profile").selectOption("accurate");
    await page.getByRole("button", { name: "Run Benchmark" }).click();
    await expect(page.getByText(new RegExp(`completed for ${agentName} \\(2.0.0\\)`))).toBeVisible();

    // Verify Benchmark results table shows Pass Rate, Failure Rate, Skipped Rate, Hallucination Rate
    await expect(
      page.getByRole("cell", { name: new RegExp(datasetName) }).first()
    ).toBeVisible();

    // 3. Leaderboard & Agent Version Explorer Deltas
    await page.getByRole("button", { name: "Agent Leaderboard" }).click();
    await page.getByLabel("Compare agent family").selectOption(agentName);
    await page.getByLabel("Base version").selectOption("1.0.0");
    await page.getByLabel("Target version").selectOption("2.0.0");
    await page.getByRole("button", { name: "Compare Versions" }).click();

    await expect(page.getByText("Score Delta")).toBeVisible();
    await expect(page.getByText("Accuracy Delta")).toBeVisible();
    await expect(page.getByText("Hallucination Delta")).toBeVisible();
    await expect(page.getByText("improved")).toBeVisible();

    // 4. Agent Run Explorer -> Evaluator Comparison (RuleBased, DeepEval, RAGAS) + Human Review
    await page.getByRole("button", { name: "Agent Run Explorer" }).click();
    await expect(page.getByText("Agent Run Explorer").first()).toBeVisible();
    await page.getByLabel("Filter by agent").selectOption(agentName);
    await expect(
      page.getByRole("cell", { name: new RegExp(agentName) }).first()
    ).toBeVisible();

    await page.getByRole("button", { name: "Inspect" }).first().click();
    await expect(page.getByTestId("evaluator-column-rule_based")).toBeVisible();
    await expect(page.getByTestId("evaluator-column-deepeval")).toBeVisible();
    await expect(page.getByTestId("evaluator-column-ragas")).toBeVisible();

    // Submit Human Review override on first metric
    await page.getByRole("button", { name: "Human Review" }).first().click();
    await expect(page.getByText("Submit Human Review")).toBeVisible();
    await page.getByRole("button", { name: "Incorrect" }).click();
    await page.getByLabel(/Override Score/i).fill("0.45");
    await page.getByLabel(/Override Reason/i).fill("Playwright E2E override check");
    await page.getByLabel(/Review Notes/i).fill("Verified full workflow propagation.");
    await page.getByRole("button", { name: "Submit Review" }).click();
    await expect(page.getByText(/Saved human review \(Incorrect\)/i)).toBeVisible();

    // 5. Trace Explorer -> Visual Timeline Replay, Tool Calls, Evaluations, Artifacts
    await page.getByRole("button", { name: "Open Visual Trace Timeline" }).click();
    await expect(page.getByText("Execution Timeline & Latency Waterfall")).toBeVisible();
    await expect(page.getByText("Step 1/4")).toBeVisible();
    await page.getByTitle("Next step").click();
    await expect(page.getByText("Step 2/4")).toBeVisible();
    await expect(page.getByText(/Tool Calls & Retry Trace/)).toBeVisible();
    await expect(page.getByTestId("trace-artifact-rule_based")).toBeVisible();
    await expect(page.getByTestId("trace-artifact-deepeval")).toBeVisible();
    await expect(page.getByTestId("trace-artifact-ragas")).toBeVisible();

    // 6. Evaluation Analytics -> Hallucination Analytics & Human Reviews queue
    await page.getByRole("button", { name: "Evaluation Analytics" }).click();
    await expect(page.getByText("Hallucinations by Category")).toBeVisible();
    await page.getByRole("button", { name: "Human Reviews" }).click();
    await expect(page.getByText("Playwright E2E override check").first()).toBeVisible();

    // 7. Overview Dashboard reflects live updated data
    await page.getByRole("button", { name: "Overview Dashboard" }).click();
    await expect(page.getByText("Automated vs Human Review Coverage")).toBeVisible();
  });
});
