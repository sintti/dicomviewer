# PACS access: what we can build against (redesign step 17)

Step 17 of the UI redesign plan is a question, not a feature: before steps
18 to 22 build server settings, search, grouping, opening into slots and the
safety rules, find out what PACS access is really available. This file
records what was found, what is decided, and what is still open for the
product owner.

Status: **draft, waiting on the product owner's answers** (section 4).

## 1. What the plan assumed, and what is different here

The design was drawn as a web page, so the plan asks whether "the browser
talks to the server directly, or through a small proxy". The viewer is a
desktop application (PySide6), so that question falls away:

- **Decided: the application talks to the server directly.** There is no
  browser, so no cross-origin (CORS) limit and no page source where a
  password could leak. A proxy would only be needed if a hospital network
  allowed nothing else, and then it would be theirs, not ours.
- "Not in the page source or browser storage" (step 18) becomes: **not in
  the settings file**. Passwords and tokens go to the operating system's
  credential store (macOS Keychain, Windows Credential Manager) through the
  `keyring` package; the settings keep only the server's name, address and
  user name.

## 2. The two ways to reach a PACS

| | DICOMweb (QIDO-RS, WADO-RS) | Classic DIMSE (C-FIND, C-MOVE / C-GET) |
|---|---|---|
| Transport | HTTPS, one port, through ordinary firewalls and proxies | DICOM's own TCP protocol; C-MOVE needs the PACS to connect *back* to the viewer |
| Login | HTTP Basic, or a bearer token (often OAuth 2 / OpenID Connect) | None in the protocol; access by AE title and IP address, set up by the PACS administrator |
| Search | QIDO-RS: patient name, ID, accession, modality, date; results paged with `limit` and `offset` | C-FIND: the same keys; paging is not standard |
| Retrieve | WADO-RS: a series or instance as multipart DICOM, which pydicom reads | C-GET (straight back) or C-MOVE (to a listening port the viewer opens) |
| Python | `httpx` or `requests`, already common | `pynetdicom` (MIT), 3.0.4 current |
| Supported by | Orthanc (plugin), dcm4chee-arc, Google Cloud Healthcare, Azure Health Data Services, AWS HealthImaging, most PACS sold since about 2018 | Every PACS |

**Recommendation: DICOMweb first.** It matches the design's search and
paging, works through hospital firewalls without the PACS administrator
opening a port back to each workstation, and needs no new library beyond an
HTTP client. DIMSE can follow as a second connection type if a target PACS
offers nothing else; the search and open screens would not change.

## 3. Test servers

- **In the test suite:** a small fake DICOMweb server in `tests/`, run on
  localhost, answering QIDO-RS and WADO-RS from the factory datasets. It
  needs no network, which the cloud test environment does not allow for
  outside hosts (the public Orthanc demo, `orthanc.uclouvain.be/demo`, was
  not reachable from here), and it can be made slow, empty or failing on
  purpose for step 19's states.
- **By hand:** Orthanc with its DICOMweb plugin (the `orthancteam/orthanc`
  image with `DICOM_WEB_PLUGIN_ENABLED=true`) on a developer machine, loaded
  with anonymised sample studies. The public Orthanc demo server also offers DICOMweb, read
  only.
- **The real one:** only the product owner can say (section 4).

## 4. Questions for the product owner

1. **Which PACS will the viewer actually connect to first?** Product or
   vendor, and whether it offers DICOMweb. If it does not, DIMSE moves up.
2. **How does it log in?** User name and password (HTTP Basic), a token
   from a hospital sign-in (OAuth 2 / OpenID Connect), or a VPN with no
   login of its own.
3. **Is there a test server or test account**, with anonymised data, that
   the viewer can be tried against before real patient data?
4. **Data protection.** Retrieved studies hold patient data:
   - May the viewer keep retrieved files on disk after it closes (a cache),
     or must they live in memory or a temporary folder deleted on exit?
   - Should opening a study be logged, and where (audit trail)?
   - Who is the data controller, and is a data processing agreement or a
     DPIA (GDPR) needed before connecting to a hospital PACS?
5. **Intended use.** Is the viewer for research and review only, or for
   diagnosis? A viewer used for diagnosis is a medical device (EU MDR,
   software as a medical device), which changes what must be validated and
   documented. The app should say "not for diagnostic use" if that is the
   answer.
6. **Session length.** Step 22 ends the session after inactivity: how long?
   (A common hospital default is 15 minutes.)

## 5. What steps 18 to 22 do until the answers come

They are built against DICOMweb and the fake test server, with the
connection kept behind one small interface (`search`, `series_of`,
`retrieve`) so a DIMSE connection can be added beside it. Nothing stores a
password outside the credential store, nothing caches patient data on disk,
and the session timeout is a setting with 15 minutes as its default, each to
be revisited when section 4 is answered. The viewer opens files, so step 20
writes a retrieved study to a temporary folder, readable by the user only,
that is deleted when the window closes (SRS-064): not a cache. Step 22
(SRS-066) ends the session after 15 minutes without activity, set in the
servers dialog, and says "Not for diagnostic use" in the status bar until
§4.5 is answered.
