# SAP Work Order Tool

## 2026.12.23.3 — 2026-12-23

- Reloading SAP now reapplies the current SAP values over local board edits, keeping the replaced planned values restorable from the card detail.
- Partial date restore keeps Planner cards valid with the stop date never before the start date.

## 2026.12.23.2 — 2026-12-23

- Planner now shows SAP changes in a compact collapsible callout on the card detail; expand it to see the changed field, current SAP value, your planned value and change time, with a quick restore action per field.

## 2026.12.23.1 — 2026-12-23

- Planner reloads from SAP now update changed SAP values on the board automatically, while keeping planned values that were replaced as restorable changes in the card detail and sync result.
- Planner has SAP sync settings in the actions menu. Auto-apply can be turned off; changed cards then let you choose between using SAP values or keeping your own values.
- Planner's NEW markers now only mark orders added by a later reload, clear on the next reload, and are no longer shown on the initial import.

## 2026.12.22.8 — 2026-12-22

- Dropping a card after reordering it in Planner's General backlog no longer briefly flashes the card back at its old position.

## 2026.12.22.7 — 2026-12-22

- Dragging a single card one place down in Planner's General backlog now lands exactly one slot lower instead of jumping two cards.

## 2026.12.22.6 — 2026-12-22

- Dragging a multi-selection inside Planner's General backlog, or from the General backlog onto the board, now moves every selected card instead of only the dragged one.

## 2026.12.22.5 — 2026-12-22

- In Planner, clicking the General backlog header text now folds or unfolds the rail, and the team-row chevron arrow is part of the clickable fold target.
- The Planner TEAM header now shows a total card counter instead of helper text; the folded team and team-backlog headers share the same aligned arrow/count layout.
- Planner's team, team-backlog and Teams modal counters now exclude cards in the general backlog.

## 2026.12.22.4 — 2026-12-22

- In the Planner folded team column, rotated team names and their order counts now sit at the top of each lane and stay visible while scrolling a tall lane. Expanded team headers (technicians, order/hour stats and load bar) also stay sticky at the top of tall lanes while scrolling.

## 2026.12.22.3 — 2026-12-22

- Planner's team header column can now fold to a narrow strip showing only a top expand arrow, rotated team names with their order-count badges pinned at the lane bottom; collapsed team rows no longer show a redundant Collapsed badge.

## 2026.12.22.2 — 2026-12-22

- SAP Import now applies any selected user status when creating a work order in SAP, not only 60RE.

## 2026.12.22.1 — 2026-12-22

- Planner team headers now highlight and collapse or expand only when hovering or clicking the team name itself.
- Several technician pills can be pinned at once, and hovering or pinning a technician highlights matching cards in both Week and Day view.

## 2026.12.21.8 — 2026-12-21

- Planner technician pills use a slightly larger font, highlight a technician's cards when hovering anywhere on the pill, and keep the inline rename box aligned with the pill row.
- Planner team headers now have a visible border and hover highlight; collapsed team lanes show a clear Collapsed badge, roomier text, and a visible card counter in Day view as well as Week view.

## 2026.12.21.7 — 2026-12-21

- Planner team lanes now show planned hours from the actual SAP start/stop times, only collapse or expand when clicking the team header, and give the header text more breathing room.
- In Planner Week view, hovering a day header highlights it and clicking it opens that day directly in Day view.
- Double-clicking a Planner card now toggles the details panel open and closed, including cards in the general backlog rail.

## 2026.12.21.6 — 2026-12-21

- In Planner Week view, dragging a card left near the start of the visible timeline now auto-scrolls horizontally before snapping to the team backlog; the team-backlog snap only triggers 24 px into the backlog column, matching Day view.

## 2026.12.21.5 — 2026-12-21

- Planner Week view `+N more` overflow chips can now be clicked to expand all hidden cards inline, and the expanded stack shows a **Show less** chip to collapse it again.
- Planner now keeps a persistent team catalogue populated from IW38 orders: every discovered team is stored and shown as a lane by default, even when all cards are in the general backlog. The TEAM header has a **Teams** button opening a dialog to show/hide teams and add custom workplace codes; hidden team choices are saved.

## 2026.12.21.4 — 2026-12-21

- Dragging a multi-selection onto the Planner general backlog rail now moves every selected card, not only the dragged card.
- Pressing Escape during a Planner Day-view drag now cancels the complete drag state and leftovers.
- Planner keeps team lanes available when every card is parked in the general backlog, so cards can be dragged from the rail back onto the board.
- Dragging between the Planner general backlog rail and the board now auto-scrolls both surfaces near their edges (including past the app window), keeps the drop overlay clamped to the rail, and clears the rail drop indicator when returning to the board.

## 2026.12.21.3 — 2026-12-21

- Planner general backlog cards now stay clipped beneath the rail header while scrolling.
- Dragging a card up or down in the Planner general backlog now auto-scrolls the rail near its edges, including past the app window, without snapping the card back.
- Dragging a card near the Planner board edges now auto-scrolls vertically (and horizontally in Week view), including past the app window, keeping the drop preview at the nearest edge instead of snapping back.
- In Planner Week view, dragging the bottom card out of a day column now reserves its ghost placeholder row instead of letting the lane collapse onto it.
- Clear planner and Discard all in Planner now confirm in an in-app modal with Cancel and a red confirm button instead of the system prompt.
- Fixed Planner actions menu clicks being dropped: Reload SAP, Discard all and Clear planner now actually run, keeping the menu alive until Tk dispatches the selected item.
- Editing a same-day Planner card so start and stop times match, or collapsing a multi-day card to one day with equal times, now moves the stop time 30 minutes later so the card stays visible in Day view.
- Technician highlighting in Planner Day view now draws a solid halo ring behind cards, removing notched/broken borders when a card starts or ends on a half-hour mark.
- Fixed Planner dragging for clipped multi-day cards: cards in a team backlog can be dragged back onto a day, cards can be dragged into a team backlog from the board, and cards in Week or Day view can be dragged to the general backlog rail.
- Moving a Planner card into a team backlog now applies the configured team-backlog status (default 50RS), also when its original multi-day dates are restored; leaving a team backlog for a day applies the day status (default 60RE).
- In Planner Day view, dragging a planned card into the team backlog column now parks it there instead of auto-panning the timeline left indefinitely; the snap only triggers 24 px into the backlog column so the left-edge auto-pan stays usable first.
- Double-clicking the current week label (Wxx) in the Planner day-selection timeline now resets hidden days and shows all seven weekdays again.

## 2026.12.21.2 — 2026-12-21

- Planner actions menu now includes Clear planner with a confirmation step; clearing removes all cards and keeps the planner empty on the next open. Discard all also requires confirmation.
- Planner timeline day/week highlights and hidden-day counts no longer include cards sitting in the general or team backlog.

## 2026.12.21.1 — 2026-12-21

- Planner now fits laptop screens, scrolls Week columns horizontally, marks cards continuing beyond the visible days, and keeps Saturday and Sunday available.
- Reloading SAP in Planner keeps board changes and local order, adds new orders with a NEW marker, and flags orders whose SAP values changed while keeping the board value.
- Planner has a compact single-row five-week timeline with clickable weeks and days, planned-work underlines, localized month and day text, and Ctrl+click to show or hide individual weekdays.
- Planner now removes the redundant Details button, combines reload/discard into an actions menu, and turns Compact/Ruim into an icon toggle.
- Planner cards can be cloned into local draft cards marked DRAFT until SAP Send creates their new work orders; drafts can be filtered and deleted.
- General backlog eligibility in Planner is now an AND filter over selected workplaces and selected user statuses, saved with the board; cards that do not match stay in their team lanes.
- General backlog ordering now follows rail rank only, so cards with and without SAP dates can be reordered past each other anywhere in the rail.
- Planner places backlog cards on a day with default hours (Week view 07:00–17:00; Day view 2 hours from the drop time). Moving a card back to the general or team backlog restores the original SAP dates/times, while moving from the general backlog to a team backlog keeps them unchanged.
- Reordering cards inside the Planner general backlog rail now previews the card live in its target slot, swaps over neighbour card centres, and marks the original slot with a blue line instead of using a floating ghost; dragging a card out to the board leaves a ghost card in its rail slot.
- Reordering cards in a Planner team/day column now ignores cards sitting in the general backlog rail, so visible cards can reach the last row of that day instead of being blocked by hidden card ranks.
- Dragging a card from the Planner general backlog now applies configurable user-status transitions (defaults: team backlog 50RS, day 60RE, back to backlog 10CR), shows a preview card at the target team/day it will land on, and stages the status changes for SAP like other edits.
- Clicking a card in the Planner general backlog rail now highlights its selected border immediately.
- In Planner Day view, dragging a planned card vertically to another team lane moves the whole card to that team without changing its dates or times, including multi-day cards; clipped multi-day cards in Week view can also be dragged vertically to another team, with a ghost placeholder left in the old lane.
- Multi-day cards can still be reordered vertically within their own team/day column, including long cards clipped by the visible week, without shifting sibling days.
- In Planner Week view, multi-day cards whose start and end dates are both visible can still be dragged across days; long cards clipped by the visible week keep horizontal body drag off and use the card date fields instead, while a visible outer edge still resizes its own date. Day view keeps horizontal body drag for same-day cards only.
- Planner Day view now opens zoomed to about 06:00–18:00 on wide screens, uses larger readable card text, and the Compact/Ruim toggle now also adjusts Day card height.
- Dragging or resizing cards in Week view now shows a live start–end date badge; multi-day Day-view edge drags include the date in the time badge.
- Planner Day view scrolls through the full 24 hours, auto-pans while dragging near the edges, keeps short cards from overlapping, and pins priority markers at the visible card edge.
- Ctrl+clicking another day in Planner's Day view opens both days in Week view.

## 2026.12.20.9 — 2026-12-20

- Settings → Update now shows the release-note text correctly on Windows PCs using the standard regional text encoding.

## 2026.12.20.8 — 2026-12-20

- Settings → Update now shows the installed version's release notes even when you are already on the latest version.

## 2026.12.20.7 — 2026-12-20

- Print Orders now highlights not-released orders across the whole row in amber, making them easier to spot without using the error red.
- Settings → Update now shows the actual release notes instead of only a version title when the release notes are not in the README.

## 2026.12.20.6 — 2026-12-20

- Order Search now loads the IW38 results in the background, recognises SAP columns across languages and layouts, and shows a clear in-window notice when the order-number column is missing instead of guessing.
- Order Search keeps its results and recognised columns when reopened during the same session.
- Print Orders now recognises open/not-released SAP statuses in Dutch and French exports (for example `OPEN` and `OUV`) instead of treating them as unknown.

## 2026.12.20.5 — 2026-12-20

- Print Orders loading the IW38 list now runs in the background, stays aligned while filtering, and shows a clear in-window notice when required or optional columns are missing.
- Planner now keeps loading cards when optional IW38 columns are missing and shows the same clear in-window notice; a missing order-number column blocks the load and lists the available columns.

## 2026.12.20.4 — 2026-12-20

- Planner loading the IW38 list now runs in the background, so the Planner window stays responsive while SAP is working.

## 2026.12.20.3 — 2026-12-20

- Planner loading the IW38 list now reliably resolves the SAP result grid on systems where SAP reports the grid control name without its type prefix.

## 2026.12.20.2 — 2026-12-20

- Planner loading the IW38 list now works when SAP omits an extra status/monitor column from the export, and tolerates SAP changing the grid or export-dialog control IDs.

## 2026.12.20.1 — 2026-12-20

- Planner: a new work-order board is available for Power Users, with team swimlanes, per-day ordering, an hour-by-hour Day timeline for planned start/finish dates and times, overlap warnings, technician rosters with colours/highlighting, and priorities 1–8.
- Planner can load the open IW38 work-order list from SAP. Loading works across SAP languages, column orders and column widths, and clearly reports missing required columns.
- Planner saves card edits and view state locally for later SAP updates.

## 2026.11.25.1 — 2026-11-25

- Print Orders team summaries now follow the chosen tool-window language (Dutch, French, English or Spanish), with larger labels, slightly larger order images and a clearer technician table with no notes line.
- Dependency updates now replace only the packages that actually changed and restore the previous package if Windows blocks a file, so an interrupted update cannot leave a broken package. Reverting to an earlier version now restores that version's pinned packages correctly.

## 2026.11.24.6 — 2026-11-24

- Print Orders team summaries now keep the first order image instead of replacing it with the no-image placeholder.

## 2026.11.24.5 — 2026-11-24

- If Windows locks a package file during Update, the app now remembers the pending installation and finishes it after a restart, before opening the tool windows.

## 2026.11.24.4 — 2026-11-24

- Runtime dependencies are now installed directly from verified wheels, so a damaged or missing pip installation can no longer block Planner or Print Orders updates.

## 2026.11.24.3 — 2026-11-24

- If a PC's bundled Python package installer is damaged, Update now repairs it automatically and retries the offline dependency installation.

## 2026.11.24.2 — 2026-11-24

- Print Orders still opens and normal merging still works when the optional team-summary packages are missing; enabling team summaries now explains exactly which packages to install.
- Required Planner and Print Orders packages are now bundled as verified wheels and installed by the internal updater, including during revert. Settings → Update can install or retry dependencies without another download, and Planner explains missing CustomTkinter instead of opening blank.

## 2026.11.24.1 — 2026-11-24

- Print Orders can optionally group the merged packet by workcenter/team. Each section starts with a visual summary, technician/start-stop writing space and four blank boxes for later work, followed by that team's tagged orders. Team colors can be customized per PC, and blank pages keep every team and order aligned for double-sided printing.

## 2026.11.23.16 — 2026-11-24

- Restored the previous docked-toolbar behaviour and removed the temporary Dock Diagnostic and DPI Mode Test windows. The occasional size change on a mixed-DPI monitor when a helper crosses screens is accepted for now.

## 2026.11.23.3 — 2026-11-23

- The collapsed docked toolbar now restores after 200 ms of hover.

## 2026.11.23.2 — 2026-11-23

- The collapsed docked toolbar now restores after 400 ms of hover instead of 1 second.

## 2026.11.23.1 — 2026-11-23

- Editing a main-toolbar button no longer disappears when the docked toolbar auto-hides.
- Tool-window scripts can be customised per PC and survive updates. Settings → Tool windows shows which scripts differ, a diff against the shipped script, and a reset for one script or the whole tool. Local changes are re-applied automatically where possible; a collision is flagged for review.

## 2026.11.22.4 — 2026-11-22

- Settings, the Helpers card and the Update tab follow the chosen tool-window language (Dutch, French, English and Spanish).

## 2026.11.22.3 — 2026-11-22

- The toolbar's week indicator now follows the clock when the app stays open into a new week.

## 2026.11.22.2 — 2026-11-22

- Settings has a new layout: General, Tool windows, Advanced and Update.
- The Tool windows tab shows a screenshot and description for each tool, with one Enable switch and an Open now button.
- Updates now happen on an Update tab inside Settings; the separate update window is gone.
- The SAP Import planner group and SAP system are set in Settings; the Import window no longer duplicates them.
- The main toolbar's Tools and Settings menus are replaced by a Helpers card, opened from a button on both the docked and undocked toolbar.
- Dock top and Auto-hide are no longer in Settings; double-click the logo to dock or undock.

## 2026.11.22.1 — 2026-11-22

- The docked toolbar opens at its normal height after the last helper window is closed while it is hidden.

## 2026.11.21.3 — 2026-11-21

- SAP Import: right-click a row or a selection to upload only those orders to SAP.
- The purchase-request helper keeps working when SAP changes the screen number behind the ATB form.
- Power users can wildcard every MEGUI screen id in the script editor with one click.

## 2026.11.21.2 — 2026-11-21

- The docked toolbar no longer closes the revision dropdown while you choose a value.

## 2026.11.21.1 — 2026-11-21

- The update window shows what an update contains and can restore the version you updated from.
- Choose which tool windows appear from Settings; turning SAP Import off also removes its BCsys counter and status from the toolbar.
- A BCsys outage no longer freezes the toolbar. The indicator says "BCsys unreachable" and retries on click, then resumes the normal check.
- Print Orders stays responsive while it builds PDFs from large photo attachments.
- The docked toolbar keeps its size when a helper window moves to another screen, and waits a second on hover before unfolding.
- Print Orders opens in the right mode: an order already open in IW32 shows its details instead of the list; otherwise the IW38 list opens.
- Process Selected, Retry Failed and Merge PDFs appear only when they apply. A run without errors stitches every processed order automatically; after an error nothing is stitched, and the Auto-merge option is gone.
- Developer toggles (Debug Mode, Debug Console, Fake SAP) are hidden unless Power User is enabled.

## 2026.11.17.1 — 2026-11-17

- Print Orders now reads SAP list exports in Dutch, French, English and Spanish. Columns are recognised by meaning rather than position or heading, so a different column order or a missing optional column no longer breaks the tool.
- When no status column is available, orders are marked Unknown and Print Orders asks before processing them; unrecognised status values are no longer reported as "No Release".
- Tool windows can follow the Windows language, with a manual language choice in Settings.
- The window is called Print Orders again.
- The Scripts menu in Print Orders is hidden unless Power User is enabled.

## 2026.11.02.3 — 2026-11-02

- The Print Orders window is now called Process Orders, which better matches what it does.
- Completed results are kept as one PDF per single order and one merged PDF per batch; the separate work-order and photo parts are deleted after combining.
- Processing a single order again asks before overwriting its PDF and history entry.
- Merge and auto-merge always use every DONE order visible in the table, so a manually processed order is included in the next batch merge.
- A typed or IW32 order that is not in the loaded list joins the table as a DONE row when a list is loaded.
- History shows one clear description per result instead of repeating the order, status and file details.

## 2026.11.02.2 — 2026-11-02

- Print Orders now loads the open IW38 list automatically, keeps a manual Load button, and can print one order, selected rows, or all visible rows.
- Print Orders supports text and SAP user-status filtering (multi-select), retry failed orders, row multi-select, double-click actions and a vertical scrollbar.
- Completed PDFs are kept in a dated output folder with clear file names, and a searchable History pane lists recent runs, opens their PDFs and re-prints an order.
- Print Orders settings (auto-merge, stop on error, maximum attachments, PDF layout) and script editing now live in menus instead of a row of small buttons.

## 2026.11.02.1 — 2026-11-02

- Print Orders can print the single order already open in IW32, without exporting the IW38 grid first.
- Fixed the Print Orders grid squashing its columns instead of scrolling horizontally.

## 2026.10.31.5 — 2026-10-31

- SAP Import: cancelled, failed and pending rows now follow the same rules everywhere, so status chips, colours and counters can no longer disagree after a run.

## 2026.10.31.4 — 2026-10-31

- Docked toolbar now has a Helpers rail for Purchase Request, Print Orders, SAP Import and Revisions; its gear opens Settings. The docked menu bar is gone, so dropdowns no longer fight the docked window.
- Fixed docked auto-hide getting stuck while the order lookup was open, and week-revision dialogs disappearing when the toolbar auto-hid.
- Opening an ATB, work order, or created document in SAP now brings the SAP GUI to the front.
- A newly created ATB now appears in the ATB overview grid immediately.
- Upload metadata now asks for a document type (PROFORMA prefilled); selecting an ATB prefills the description with its vendor.
- Plant, storage location, purchasing group, purchasing org, material group and G/L account moved into a collapsed Advanced settings panel; it turns red and stays open while one is empty.
- Power User setting enables right-click editing of tool-window buttons; all end-user edits to defaults, labels and column layouts now survive updates.
- History is grouped by latest activity, supports searching every field, and has a clear-search button and filtered count.
- Late uploads move the order into the latest day; old orders are no longer dropped from history.
- Copying a work order includes its whole ATB/upload tree; descriptions are capped at 50 characters, supplier is shown per ATB, and groups have visual dividers with Created/Updated/Uploaded dates.
- SAP Import now uses its own indigo accent for its title bar and primary buttons.

## 2026.10.31.3 — 2026-10-31

- Main toolbar buttons can be customised per user: right-click a button to change its label or SAP script, and your changes are kept across updates.
- Updates are checked and applied from Settings; your settings and toolbar scripts are preserved.
- No console windows flash while checking for or applying an update.
