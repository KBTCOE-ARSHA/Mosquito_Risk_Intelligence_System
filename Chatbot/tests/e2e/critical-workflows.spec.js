const { test, expect } = require("@playwright/test");

const ADMIN_TOKEN = "arsha-e2e-admin-token";
const REPORT_NOTES = "E2E fixture: covered water container requires human inspection.";
const JURISDICTION = "West";

// Valid 1x1 PNG kept in memory so the suite needs no generated or external files.
const REPORT_IMAGE = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=",
  "base64",
);

async function openCitizenUi(page) {
  await page.route("https://**", (route) => route.abort());
  await page.route("**/health/ready", (route) => route.fulfill({
    status: 200,
    contentType: "application/json",
    body: JSON.stringify({ status: "ready", version: "e2e" }),
  }));
  await page.goto("/ui");
  await expect(page.locator(".brand-name")).toHaveText("ARSHA");
  await expect(page.getByRole("heading", { name: "How can I help today?" })).toBeVisible();
  await expect(page.locator("#welcomeBanner")).toBeVisible();
}

test.describe.serial("ARSHA critical browser workflows", () => {
  test("citizen assistant smoke keeps staff data protected", async ({ page, request }) => {
    await openCitizenUi(page);

    const bodyColor = await page.locator("body").evaluate(
      (element) => getComputedStyle(element).backgroundColor,
    );
    expect(bodyColor).toMatch(/rgb\((0|7|8|9|10|11|12|13|14|15),/);

    await expect(page.locator("#reportsList")).toHaveCount(0);
    await expect(page.getByText("Officer Inspection Notes:")).toHaveCount(0);

    const reportsResponse = await request.get("/reports");
    expect(reportsResponse.status()).toBe(401);
    const gisResponse = await request.get("/operational/hotspots/gis");
    expect(gisResponse.status()).toBe(401);

    await page.locator("#questionInput").fill("How can I reduce mosquito breeding at home?");
    await page.locator("#sendBtn").click();
    await expect(page.getByText("ARSHA deterministic offline guidance is ready for browser verification.")).toBeVisible();
    await page.getByText("Sources · 1").click();
    await expect(page.getByText("Deterministic E2E guidance fixture")).toBeVisible();

    await page.locator("#sidebarToggleBtn").click();
    await expect(page.locator("#sidebar")).toHaveAttribute("aria-hidden", "false");
    await page.keyboard.press("Escape");
    await expect(page.locator("#sidebar")).toHaveAttribute("aria-hidden", "true");

    await page.locator("#sovereigntyToggleBtn").click();
    await expect(page.locator("#sovereigntyPanel")).toHaveAttribute("aria-hidden", "false");
    await page.keyboard.press("Escape");
    await expect(page.locator("#sovereigntyPanel")).toHaveAttribute("aria-hidden", "true");
  });

  test("staff answer in flight cannot reappear after switching to citizen", async ({ page }) => {
    await openCitizenUi(page);

    await page.locator("#roleSwitchBtn").click();
    await page.locator('input[name="userRoleChoice"][value="administrator"]').check();
    await page.locator("#staffTokenInput").fill(ADMIN_TOKEN);
    await page.locator("#saveRoleBtn").click();
    await expect(page.locator("#currentRoleBadge")).toContainText("Administrator");

    await page.locator("#questionInput").fill("E2E delayed staff response");
    await page.locator("#sendBtn").click();
    await expect(page.locator("#sendBtn")).toBeDisabled();

    await page.evaluate(() => {
      const citizenRole = document.querySelector('input[name="userRoleChoice"][value="citizen"]');
      citizenRole.checked = true;
      citizenRole.dispatchEvent(new Event("change", { bubbles: true }));
      document.getElementById("saveRoleBtn").click();
    });
    await expect(page.locator("#currentRoleBadge")).toContainText("Citizen");

    await page.waitForTimeout(1000);
    await expect(page.getByText("PROTECTED_DELAYED_STAFF_ANSWER")).toHaveCount(0);
    await expect(page.getByText("Protected staff evidence")).toHaveCount(0);
  });

  test("report submission completes the human workflow and authorized GIS path", async ({ browser, request }) => {
    const citizenContext = await browser.newContext({
      permissions: ["geolocation"],
      // Reuses the established promotion fixture coordinates from the Python suite.
      geolocation: { latitude: 19.9975, longitude: 73.7898, accuracy: 12.5 },
    });
    const citizenPage = await citizenContext.newPage();
    await openCitizenUi(citizenPage);

    await citizenPage.locator("#photoInput").setInputFiles({
      name: "report-fixture.png",
      mimeType: "image/png",
      buffer: REPORT_IMAGE,
    });
    await expect(citizenPage.locator("#imagePreviewCard")).toBeVisible();
    await citizenPage.locator("#gpsBtn").click();
    await expect(citizenPage.locator("#gpsPreviewCard")).toBeVisible();
    await citizenPage.locator("#questionInput").fill(REPORT_NOTES);

    const submissionPromise = citizenPage.waitForResponse(
      (response) => response.url().endsWith("/reports") && response.request().method() === "POST",
    );
    await citizenPage.locator("#sidebarToggleBtn").click();
    await citizenPage.getByRole("button", { name: "Report a breeding site", exact: true }).click();
    await citizenPage.locator("#reportSubmitBtn").click();
    const submissionResponse = await submissionPromise;
    expect(submissionResponse.status()).toBe(200);
    const submittedReport = await submissionResponse.json();
    expect(submittedReport.status).toBe("pending_verification");
    expect(submittedReport).not.toHaveProperty("admin_notes");
    expect(submittedReport).not.toHaveProperty("image_url");
    const reportId = submittedReport.report_id;

    const receipt = citizenPage.locator(".msg-row.assistant").filter({ hasText: reportId });
    await expect(receipt).toContainText("STATUS: PENDING VERIFICATION");
    await expect(receipt).toContainText("unverified citizen input");
    await expect(receipt).not.toContainText("Officer Inspection Notes");
    await expect(receipt).not.toContainText("Assign Jurisdiction");

    const stillProtected = await request.get(`/reports/${reportId}/image`);
    expect(stillProtected.status()).toBe(401);
    await citizenContext.close();

    const staffContext = await browser.newContext();
    const staffPage = await staffContext.newPage();
    await staffPage.route("https://**", (route) => route.abort());
    await staffPage.goto("/dashboard");
    await expect(staffPage.locator("#reportsList")).toContainText("Please authenticate");
    await expect(staffPage.getByText(REPORT_NOTES)).toHaveCount(0);

    await staffPage.locator("#staffTokenInput").fill(ADMIN_TOKEN);
    await staffPage.locator("#authBtn").click();
    await expect(staffPage.locator("#authStatusText")).toContainText("e2e_admin (admin)");

    let reportCard = staffPage.locator(`#card-${reportId}`);
    await expect(reportCard).toContainText(REPORT_NOTES);
    await expect(reportCard).toContainText("PENDING VERIFICATION");

    const assignmentPromise = staffPage.waitForResponse(
      (response) => response.url().endsWith(`/reports/${reportId}/jurisdiction`) && response.request().method() === "PATCH",
    );
    await reportCard.getByLabel(`Jurisdiction for ${reportId}`).selectOption(JURISDICTION);
    await reportCard.getByRole("button", { name: "Assign Jurisdiction" }).click();
    const assignmentResponse = await assignmentPromise;
    expect(assignmentResponse.status()).toBe(200);
    expect((await assignmentResponse.json()).detected_zone).toBe(JURISDICTION);
    reportCard = staffPage.locator(`#card-${reportId}`);
    await expect(reportCard).toContainText(`Zone: ${JURISDICTION}`);
    await expect(reportCard.locator("img[alt='Report Photo']")).toBeVisible();

    const verificationPromise = staffPage.waitForResponse(
      (response) => response.url().endsWith(`/reports/${reportId}`) && response.request().method() === "PATCH",
    );
    await reportCard.locator(`#notes-${reportId}`).fill("E2E officer inspected the submitted evidence.");
    await reportCard.getByRole("button", { name: "Verify", exact: true }).click();
    const verificationResponse = await verificationPromise;
    expect(verificationResponse.status()).toBe(200);
    expect((await verificationResponse.json()).status).toBe("verified");
    reportCard = staffPage.locator(`#card-${reportId}`);
    await expect(reportCard).toContainText("HUMAN VERIFIED");
    await expect(reportCard).toContainText("e2e_admin");

    const proposalPromise = staffPage.waitForResponse(
      (response) => response.url().endsWith("/hotspot-candidates") && response.request().method() === "POST",
    );
    await reportCard.locator(`#cand-reason-${reportId}`).fill("Human-verified report warrants operational review.");
    await reportCard.getByRole("button", { name: /Propose Candidate/ }).click();
    const proposalResponse = await proposalPromise;
    expect(proposalResponse.status()).toBe(201);
    const candidateId = (await proposalResponse.json()).candidate_id;
    reportCard = staffPage.locator(`#card-${reportId}`);
    await expect(reportCard).toContainText("Hotspot Candidate Exists");
    await reportCard.getByRole("button", { name: /View candidate/ }).click();

    await expect(staffPage.locator("#candidatesSection")).toBeVisible();
    const candidateCard = staffPage.locator(`#candidate-card-${candidateId}`);
    await expect(candidateCard).toBeVisible();
    const acceptancePromise = staffPage.waitForResponse(
      (response) => response.url().endsWith(`/hotspot-candidates/${candidateId}/decision`) && response.request().method() === "POST",
    );
    await candidateCard.locator(`#candidate-decision-reason-${candidateId}`).fill(
      "Administrator accepts the inspected report for operational action.",
    );
    await candidateCard.getByRole("button", { name: "Accept Candidate" }).click();
    const acceptanceResponse = await acceptancePromise;
    expect(acceptanceResponse.status()).toBe(200);
    expect((await acceptanceResponse.json()).status).toBe("accepted");
    await expect(staffPage.locator(`#candidate-card-${candidateId}`)).toContainText("ACCEPTED");

    const acceptedCard = staffPage.locator(`#candidate-card-${candidateId}`);
    const promotionPromise = staffPage.waitForResponse(
      (response) => response.url().endsWith(`/hotspot-candidates/${candidateId}/promote`) && response.request().method() === "POST",
    );
    await acceptedCard.locator(`#promotion-reason-${candidateId}`).fill(
      "Explicit promotion after verified evidence and accepted human review.",
    );
    await acceptedCard.getByRole("button", { name: "Promote Operational Hotspot" }).click();
    const promotionResponse = await promotionPromise;
    expect(promotionResponse.status()).toBe(201);
    const hotspotId = (await promotionResponse.json()).hotspot_id;
    expect(hotspotId).toMatch(/^ophs_/);
    await expect(staffPage.locator(`#candidate-card-${candidateId}`)).toContainText("Explicitly promoted");

    await staffPage.locator("#tabGisBtn").click();
    await expect(staffPage.locator("#gisStateTitle")).toContainText("operational hotspot");
    await expect(staffPage.locator(`#gisMarkersLayer [data-hotspot-id='${hotspotId}']`)).toBeVisible();
    const hotspotListItem = staffPage.locator(`[data-action='select-hotspot'][data-hotspot-id='${hotspotId}']`);
    await expect(hotspotListItem).toContainText(JURISDICTION);
    await hotspotListItem.click();
    await expect(staffPage.locator("#gisInspectorContent")).toContainText(hotspotId);
    await expect(staffPage.locator("#gisInspectorContent")).toContainText(JURISDICTION);
    await expect(staffPage.locator("#gisSelectedLabel")).toHaveText(hotspotId);

    const publicGis = await request.get("/public/operational-hotspots/gis");
    expect(publicGis.status()).toBe(200);
    const publicGisPayload = await publicGis.json();
    expect(publicGisPayload.hotspots).toEqual([]);

    await staffPage.locator("#logoutBtn").click();
    await expect(staffPage.locator("#authStatusText")).toContainText("Access mode: PUBLIC");
    await expect(staffPage.locator(`#card-${reportId}`)).toHaveCount(0);
    await expect(staffPage.locator(`#candidate-card-${candidateId}`)).toHaveCount(0);
    await expect(staffPage.locator(`#gisMarkersLayer [data-hotspot-id='${hotspotId}']`)).toHaveCount(0);
    await expect(staffPage.getByText(REPORT_NOTES)).toHaveCount(0);
    await expect(staffPage.locator("#gisInspectorContent")).not.toContainText(hotspotId);
    await staffContext.close();
  });

  test("mobile citizen UI keeps overlays and composer usable without overflow", async ({ browser }) => {
    const context = await browser.newContext({ viewport: { width: 390, height: 844 } });
    const page = await context.newPage();
    await openCitizenUi(page);

    const composerBox = await page.locator(".chat-input-area").boundingBox();
    expect(composerBox).not.toBeNull();
    expect(composerBox.y).toBeLessThan(844);
    expect(composerBox.y + composerBox.height).toBeLessThanOrEqual(846);

    const horizontalOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(horizontalOverflow).toBeLessThanOrEqual(1);

    await page.locator("#sidebarToggleBtn").click();
    await expect(page.locator("#sidebar")).toHaveAttribute("aria-hidden", "false");
    await page.locator("#sidebarCloseBtn").click();
    await expect(page.locator("#sidebar")).toHaveAttribute("aria-hidden", "true");

    await page.locator("#sovereigntyToggleBtn").click();
    await expect(page.locator("#sovereigntyPanel")).toHaveAttribute("aria-hidden", "false");
    await page.keyboard.press("Escape");
    await expect(page.locator("#sovereigntyPanel")).toHaveAttribute("aria-hidden", "true");
    await expect(page.locator("#questionInput")).toBeVisible();
    await expect(page.locator("#sendBtn")).toBeVisible();
    await context.close();
  });
});
