"""Sample SAP data -- the single source of truth for the fake COM layer.

Data only. The object graph and resolver live in ``core/fake_com.py``;
behaviour lives in the SAP scripts in ``config/toolbar_config.json``.
``scripts/generate_fake_scenarios.py`` reads these structures to build
``config/fake_sap_scenarios.json``, which the fake loads at runtime.

The old ``mock_sap_simulator`` mixed data, file I/O and COM-shaped
responses in one class; those shapes now belong to the fake, so only the
raw datasets and the scalar/transaction seed remain here.
"""

from __future__ import annotations

# --- grid datasets -----------------------------------------------------------
# Row keys are the SAP column names the scripts read via getCellValue and
# the header names the export file is built from.

# Real ME5A headers -- must match prh_lookup_grid in toolbar_config.json or
# GridManager renders blank columns.
ME5A_PR = [
    {
        "AanvDt.": "24.09.2026",
        "ATB": "100123",
        "Pos.": "10",
        "Lev.dat.": "01.10.2026",
        "S": "",
        "R": "",
        "P": "X",
        "Artikel": "MAT123",
        "Korte tekst": "Bolt M12",
        "Hoeveelh.": "5",
        "HE": "ST",
        "Vest": "1000",
        "Mag.": "0001",
        "Vaste lev.": "",
        "Leveranc.": "Supplier A",
        "Aant. ATBs": "1",
        "BHE": "ST",
        "BestDatum": "24.09.2026",
        "Totl. wrd.": "25.00",
        "Per": "1",
        "Aanvrager": "Jansen",
        "Bew.status": "Vrijgegeven",
    },
    {
        "AanvDt.": "24.09.2026",
        "ATB": "100124",
        "Pos.": "20",
        "Lev.dat.": "05.10.2026",
        "S": "",
        "R": "X",
        "P": "",
        "Artikel": "MAT124",
        "Korte tekst": "Nut M12",
        "Hoeveelh.": "10",
        "HE": "ST",
        "Vest": "1000",
        "Mag.": "0001",
        "Vaste lev.": "",
        "Leveranc.": "Supplier B",
        "Aant. ATBs": "0",
        "BHE": "ST",
        "BestDatum": "24.09.2026",
        "Totl. wrd.": "5.00",
        "Per": "1",
        "Aanvrager": "Pieters",
        "Bew.status": "Aangevraagd",
    },
]

# IW32 IHKD attachment grid rows, keyed by SAP field names for getCellValue
# access, plus display-friendly names used by the export.
IW32_ATTACH_READ = [
    {
        "DOKAR": "PDF", "DOKNR": "10000047177", "FILENAME": "MO_2024_001.pdf",
        "FILE_SIZE": "1.2 MB", "DKTXT": "PROFORMA", "ORGFN": "MO_2024_001.pdf",
        "DOKOBJ": "MO_2024_001.pdf", "DOCUMENT_LINK_ORIGINAL": "MO_2024_001.pdf",
        "FILE_NAME": "MO_2024_001.pdf", "DESCR": "PROFORMA", "TXT": "PROFORMA",
        "Type": "PDF", "Filename": "MO_2024_001.pdf", "Size": "1.2 MB",
        "Metadata": "PROFORMA", "Status": "Uploaded",
    },
    {
        "DOKAR": "DOC", "DOKNR": "10000047178", "FILENAME": "MO_2024_002.docx",
        "FILE_SIZE": "850 KB", "DKTXT": "PROFORMA", "ORGFN": "MO_2024_002.docx",
        "DOKOBJ": "MO_2024_002.docx", "DOCUMENT_LINK_ORIGINAL": "MO_2024_002.docx",
        "FILE_NAME": "MO_2024_002.docx", "DESCR": "PROFORMA", "TXT": "PROFORMA",
        "Type": "Word", "Filename": "MO_2024_002.docx", "Size": "850 KB",
        "Metadata": "PROFORMA", "Status": "Uploaded",
    },
    {
        "DOKAR": "PDF", "DOKNR": "10000047179", "FILENAME": "PO_2024_003.pdf",
        "FILE_SIZE": "2.1 MB", "DKTXT": "PROFORMA", "ORGFN": "PO_2024_003.pdf",
        "DOKOBJ": "PO_2024_003.pdf", "DOCUMENT_LINK_ORIGINAL": "PO_2024_003.pdf",
        "FILE_NAME": "PO_2024_003.pdf", "DESCR": "PROFORMA", "TXT": "PROFORMA",
        "Type": "PDF", "Filename": "PO_2024_003.pdf", "Size": "2.1 MB",
        "Metadata": "PROFORMA", "Status": "Uploaded",
    },
]

# IW32 attachment export columns.
IW32_ATTACH_EXPORT = [
    {"Type": "PDF", "Filename": "MO_2024_001.pdf", "Size": "1.2 MB",
     "Metadata": "PROFORMA", "Status": "Uploaded"},
    {"Type": "DOC", "Filename": "MO_2024_002.docx", "Size": "850 KB",
     "Metadata": "PROFORMA", "Status": "Uploaded"},
    {"Type": "PDF", "Filename": "PO_2024_003.pdf", "Size": "2.1 MB",
     "Metadata": "PROFORMA", "Status": "Uploaded"},
]

# IW38 order search grid: technical ALV column ids in layout order, plus the
# text-export mirror (same columns minus the status-light icon, with SAP
# display headers). The Planner loader reads technical positions from the grid
# and rows from the export.
IW38_ORDER_COLUMNS = (
    "LIGHTS", "PM_SELECTED", "USTXT", "GEWRK", "PRIOK", "AUART", "ILART",
    "AUFNR", "TPLNR", "ERDAT", "KTEXT", "STTXT", "ERNAM", "REVNR", "AENAM",
    "GSTRP", "GLUZP", "GLTRP", "GSUZP",
)
IW38_ORDER_EXPORT_COLUMNS = (
    "Sel.", "Gebr.stat.", "Ver.WerkPl", "P", "Srt", "OPS", "Order",
    "Functieplaats", "Inv.datum", "Omschrijving", "Systeemstatus", "Auteur",
    "Revisie", "Bewerker", "Basisstart", "Basiseinde", "Basiseinde (2)",
    "Begin tijd",
)


def _iw38_order(**values):
    """One grid row in IW38_ORDER_COLUMNS order."""
    return {column: values.get(column, "")
            for column in IW38_ORDER_COLUMNS}


IW38_ORDERS = [
    _iw38_order(
        PM_SELECTED="X", USTXT="10CR", GEWRK="EX-VERM", PRIOK="",
        AUART="ZA02", AUFNR="4158634", TPLNR="CLWA-P03-PE-ABA01",
        ERDAT="21.04.2026", KTEXT="L3 aanvoer weegbunker",
        STTXT="VRIJ AFRV GMCP VOCA", ERNAM="DIEDERIKLE", REVNR="5226_ALL",
        AENAM="MOHAAKALA", GSTRP="24.12.2026", GLUZP="06:00:00",
        GLTRP="04.01.2027", GSUZP="06:00:00",
    ),
    _iw38_order(
        PM_SELECTED="X", USTXT="10CR", GEWRK="WP-G", PRIOK="1",
        AUART="ZA02", ILART="OVR", AUFNR="4206620",
        TPLNR="CLWA-POE-PP-FCO01-P10596", ERDAT="03.12.2026",
        KTEXT="courroies pompe uasb vers aerobie",
        STTXT="VRIJ AFRV GMCP VOCA", ERNAM="CHRISTOPHEBO", REVNR="5226_ALL",
        AENAM="CHRISTOPHEBO", GSTRP="24.12.2026", GLUZP="06:00:00",
        GLTRP="04.01.2027", GSUZP="06:00:00",
    ),
    _iw38_order(
        PM_SELECTED="X", USTXT="60RE", GEWRK="WP-G", PRIOK="6",
        AUART="ZA03", ILART="REP", AUFNR="4191743",
        TPLNR="CLWA-P04-CP-LDC01-P00954", ERDAT="29.09.2026",
        KTEXT="10H30 (magneetboor, nog stukken nodig)",
        STTXT="VRIJ DTRU AFRV GMCP VOCA", ERNAM="BJORNCL",
        REVNR="5226_ALL", AENAM="BJORNCL", GSTRP="24.12.2026",
        GLUZP="06:00:00", GLTRP="04.01.2027", GSUZP="06:00:00",
    ),
    _iw38_order(
        PM_SELECTED="X", USTXT="60RE", GEWRK="WP-M-E", PRIOK="3",
        AUART="ZA03", ILART="REP", AUFNR="4206262",
        TPLNR="CLWA-POE-PP-FCO01-P10595", ERDAT="02.12.2026",
        KTEXT="pompe 2 anaerobie 1", STTXT="VRIJ AFRV GMCP VOCA",
        ERNAM="ROBINSE", REVNR="5226_ALL", AENAM="", GSTRP="24.12.2026",
        GLUZP="06:00:00", GLTRP="04.01.2027", GSUZP="06:00:00",
    ),
]
_IW38_EXPORT_TECHS = IW38_ORDER_COLUMNS[1:]  # text export omits LIGHTS
IW38_ORDER_TITLES = dict(zip(_IW38_EXPORT_TECHS,
                             IW38_ORDER_EXPORT_COLUMNS))
IW38_ORDER_EXPORT = [
    {header: row[tech]
     for header, tech in zip(IW38_ORDER_EXPORT_COLUMNS, _IW38_EXPORT_TECHS)}
    for row in IW38_ORDERS
]
COLUMN_TITLES = {
    "iw38_orders": IW38_ORDER_TITLES,
}
COLUMN_TITLES["iw38_orders"]["GLTRP"] = "Basiseinde"

DATASETS = {
    "me5a_pr": ME5A_PR,
    "iw32_attach_read": IW32_ATTACH_READ,
    "iw32_attach_export": IW32_ATTACH_EXPORT,
    "iw38_orders": IW38_ORDERS,
    "iw38_orders_export": IW38_ORDER_EXPORT,
}

# --- PR screen paths ---------------------------------------------------------
# Concrete ME51N/ME53N paths for the fake. The scripts use SAPLMEGUI:* so the
# real backend can resolve the screen variant at runtime; the fake still needs
# one concrete tree to resolve against. 0016 is the current overview screen;
# the item detail remains 0019. Tests swap 0016 for 0013 to prove both work.
SCREEN_PATHS = [
    "wnd[0]/usr/subSUB0:SAPLMEGUI:0016/subSUB2:SAPLMEVIEWS:1100/subSUB2:SAPLMEVIEWS:1200/subSUB1:SAPLMEGUI:3212/cntlGRIDCONTROL/shellcont/shell",
    "wnd[0]/usr/subSUB0:SAPLMEGUI:0019/subSUB3:SAPLMEVIEWS:1100/subSUB2:SAPLMEVIEWS:1200/subSUB1:SAPLMEGUI:1301/subSUB2:SAPLMEGUI:3303/tabsREQ_ITEM_DETAIL/tabpTABREQDT1/ssubTABSTRIPCONTROL1SUB:SAPLMEGUI:1328/subSUB0:SAPLMLSP:0400/tblSAPLMLSPTC_VIEW/ctxtESLL-MEINS[5,0]",
    "wnd[0]/usr/subSUB0:SAPLMEGUI:0019/subSUB3:SAPLMEVIEWS:1100/subSUB2:SAPLMEVIEWS:1200/subSUB1:SAPLMEGUI:1301/subSUB2:SAPLMEGUI:3303/tabsREQ_ITEM_DETAIL/tabpTABREQDT1/ssubTABSTRIPCONTROL1SUB:SAPLMEGUI:1328/subSUB0:SAPLMLSP:0400/tblSAPLMLSPTC_VIEW/txtESLL-KTEXT1[3,0]",
    "wnd[0]/usr/subSUB0:SAPLMEGUI:0019/subSUB3:SAPLMEVIEWS:1100/subSUB2:SAPLMEVIEWS:1200/subSUB1:SAPLMEGUI:1301/subSUB2:SAPLMEGUI:3303/tabsREQ_ITEM_DETAIL/tabpTABREQDT1/ssubTABSTRIPCONTROL1SUB:SAPLMEGUI:1328/subSUB0:SAPLMLSP:0400/tblSAPLMLSPTC_VIEW/txtESLL-MENGE[4,0]",
    "wnd[0]/usr/subSUB0:SAPLMEGUI:0019/subSUB3:SAPLMEVIEWS:1100/subSUB2:SAPLMEVIEWS:1200/subSUB1:SAPLMEGUI:1301/subSUB2:SAPLMEGUI:3303/tabsREQ_ITEM_DETAIL/tabpTABREQDT4",
    "wnd[0]/usr/subSUB0:SAPLMEGUI:0019/subSUB3:SAPLMEVIEWS:1100/subSUB2:SAPLMEVIEWS:1200/subSUB1:SAPLMEGUI:1301/subSUB2:SAPLMEGUI:3303/tabsREQ_ITEM_DETAIL/tabpTABREQDT7/ssubTABSTRIPCONTROL1SUB:SAPLMEVIEWS:1101/subSUB2:SAPLMEACCTVI:0100/subSUB1:SAPLMEACCTVI:1100/ctxtMEACCT1100-SAKTO",
    "wnd[0]/usr/subSUB0:SAPLMEGUI:0019/subSUB3:SAPLMEVIEWS:1100/subSUB2:SAPLMEVIEWS:1200/subSUB1:SAPLMEGUI:1301/subSUB2:SAPLMEGUI:3303/tabsREQ_ITEM_DETAIL/tabpTABREQDT7/ssubTABSTRIPCONTROL1SUB:SAPLMEVIEWS:1101/subSUB2:SAPLMEACCTVI:0100/subSUB1:SAPLMEACCTVI:1100/subKONTBLOCK:SAPLKACB:2100/ctxtCOBL-AUFNR",
    "wnd[1]/usr/subSUB0:SAPLMEGUI:0003/ctxtMEPO_SELECT-BANFN",
    # IW38 result grid and the SAPLSPO5 text-export popup; Planner/Print Orders
    # scripts wildcard the grid suffix and popup screen numbers.
    "wnd[0]/usr/cntlGRID1/shellcont/shell",
    "wnd[1]/usr/subSUBSCREEN_STEPLOOP:SAPLSPO5:0150/sub:SAPLSPO5:0150/radSPOPLI-SELFLAG[1,0]",
]

DEFAULT_GRID = "me5a_pr"
# A fresh fake session starts on the IW38 list: Print Orders auto-loads it,
# and other scripts still navigate to their own transactions.
START_TRANSACTION = "IW38"

# --- scalar responses --------------------------------------------------------
# Path-substring -> {member: value}. Mirrors the hardcoded IW32 header/detail
# reads (order number, short text, system status, basic start, work centre).
SCALARS = {
    "STTXT": {"text": "REL VTVB"},
    "CAUFVD-AUFNR": {"text": "4001235"},
    "LTEXT": {"text": "Valve replacement - line 3"},
    "GSTRP": {"text": "28.09.2026"},
    "VAPLZ": {"text": "ME-01"},
}

# --- transactions ------------------------------------------------------------
# Per-tcode grid/export dataset + status bar seed. The fake resolves reads
# from the session's current transaction (tracked from /nXXXX writes) and
# falls back to the defaults.
_NO_DOC = {"text": "No document was created", "type": "E"}
TRANSACTIONS = {
    "ME5A": {"grid": "me5a_pr", "export": "me5a_pr", "sbar": _NO_DOC, "scalars": {}},
    "IW32": {
        "grid": "iw32_attach_read", "export": "iw32_attach_export",
        "sbar": _NO_DOC, "scalars": SCALARS,
    },
    "IW38": {"grid": "iw38_orders", "export": "iw38_orders_export",
             "sbar": _NO_DOC, "scalars": {}},
    "ME51N": {
        "grid": "me5a_pr", "export": "me5a_pr",
        "sbar": {"text": "Purchase requisition 10012345 created", "type": "S"}, "scalars": {},
    },
    "IW31": {
        "grid": "me5a_pr", "export": "me5a_pr",
        "sbar": {"text": "Order 10004567 created", "type": "S"},
        # The first-time workaround reads this; a filled value skips the workaround.
        "scalars": {"AUFPAR-PM_AUFART": {"text": "ZA01"}},
    },
    "IW21": {
        "grid": "me5a_pr", "export": "me5a_pr",
        "sbar": {"text": "Notification 10001234 created", "type": "S"}, "scalars": {},
    },
}
