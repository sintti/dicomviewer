"""pydicom 2/3 compatibility shim for the pixel-data helpers.

The pixel utilities moved package between the two major versions, and pydicom 3
also changed the colour-space contract, so both facts are resolved once here and
imported from this module everywhere else.
"""

try:                                      # pydicom 3
    from pydicom.pixels import (
        apply_color_lut, apply_modality_lut, convert_color_space,
    )
    # pydicom 3's pixel backend decodes YBR_FULL/_422 straight to RGB
    # (pixel_array's as_rgb default); converting again would corrupt the colours.
    _DECODER_CONVERTS_YBR = True
except ImportError:                       # pydicom 2
    from pydicom.pixel_data_handlers.util import (
        apply_color_lut, apply_modality_lut, convert_color_space,
    )
    _DECODER_CONVERTS_YBR = False

__all__ = [
    "apply_color_lut", "apply_modality_lut", "convert_color_space",
    "_DECODER_CONVERTS_YBR",
]
