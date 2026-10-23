"""pydicom 2/3 compatibility shim for the pixel-data helpers.

The pixel utilities moved package between the two major versions, and pydicom 3
also changed the colour-space contract, so both facts are resolved once here and
imported from this module everywhere else.
"""

try:                                      # pydicom 3
    from pydicom.pixels import (
        apply_color_lut, apply_modality_lut, convert_color_space,
    )
    from pydicom.pixels.utils import get_expected_length
    # pydicom 3's pixel backend decodes YBR_FULL/_422 straight to RGB
    # (pixel_array's as_rgb default); converting again would corrupt the colours.
    DECODER_CONVERTS_YBR = True
except ImportError:                       # pydicom 2
    from pydicom.pixel_data_handlers.util import (
        apply_color_lut, apply_modality_lut, convert_color_space, get_expected_length,
    )
    DECODER_CONVERTS_YBR = False



def release_decoded_pixels(ds) -> None:
    """Drop pydicom's cached decode of *ds*'s pixel data.

    ``Dataset.pixel_array`` keeps the array it decoded for the dataset's
    lifetime. Once the viewer has made its own rescaled or inverted copy that
    cache is a second full image held for nothing. pydicom has no public way to
    drop it; 2.x and 3.x both keep it in ``_pixel_array`` keyed by
    ``_pixel_id``, and decode again on the next access when it is empty.
    """
    if getattr(ds, "_pixel_array", None) is not None:
        ds._pixel_array = None
        ds._pixel_id = {}


__all__ = [
    "apply_color_lut", "apply_modality_lut", "convert_color_space",
    "release_decoded_pixels", "DECODER_CONVERTS_YBR", "get_expected_length",
]
