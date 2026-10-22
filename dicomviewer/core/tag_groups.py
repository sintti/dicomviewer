"""Which group of the tags panel a top-level element is listed under.

The groups follow the DICOM information model (PS3.3): who the patient is, the
study and series the image belongs to, the equipment that made it, how it was
acquired, and the image itself. Everything else, private tags included, is
"Other". Only top-level elements are grouped; a sequence's items stay under
the element that holds them.
"""

from __future__ import annotations

from pydicom.datadict import tag_for_keyword

#: The groups, in the order the panel lists them.
GROUPS = ("Patient", "Study", "Series", "Equipment", "Acquisition", "Image", "Other")


def _tags(*keywords: str) -> frozenset[int]:
    return frozenset(tag_for_keyword(k) for k in keywords)


_STUDY = _tags(
    "StudyInstanceUID", "StudyDate", "StudyTime", "StudyID", "StudyDescription",
    "AccessionNumber", "ReferringPhysicianName", "NameOfPhysiciansReadingStudy",
    "AdmittingDiagnosesDescription", "ProcedureCodeSequence",
)
_SERIES = _tags(
    "Modality", "SeriesInstanceUID", "SeriesNumber", "SeriesDescription",
    "SeriesDate", "SeriesTime", "Laterality", "BodyPartExamined", "PatientPosition",
    "ProtocolName", "OperatorsName", "PerformingPhysicianName",
    "FrameOfReferenceUID", "PositionReferenceIndicator",
)
_EQUIPMENT = _tags(
    "Manufacturer", "ManufacturerModelName", "InstitutionName",
    "InstitutionAddress", "InstitutionalDepartmentName", "StationName",
    "DeviceSerialNumber", "SoftwareVersions",
)
_IMAGE = _tags(
    "SOPClassUID", "SOPInstanceUID", "InstanceNumber", "ImageType",
    "AcquisitionNumber", "AcquisitionDate", "AcquisitionTime",
    "AcquisitionDateTime", "ContentDate", "ContentTime", "InstanceCreationDate",
    "InstanceCreationTime", "ImagePositionPatient", "ImageOrientationPatient",
    "SliceLocation", "ImageComments", "DerivationDescription",
    "BurnedInAnnotation", "LossyImageCompression",
)


def group_of(tag: int) -> str:
    """The group the element with *tag* (an int, or a pydicom Tag) is listed in."""
    tag = int(tag)
    group = tag >> 16
    if group & 1:
        return "Other"          # private
    if group == 0x0010:
        return "Patient"
    if tag in _STUDY or group == 0x0032:
        return "Study"
    if tag in _SERIES:
        return "Series"
    if tag in _EQUIPMENT:
        return "Equipment"
    if tag in _IMAGE or group in (0x0028, 0x7FE0):
        return "Image"
    if group == 0x0018:
        return "Acquisition"
    return "Other"
