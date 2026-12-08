"""
svg2gcode: convert an image to gcode.
"""

import os
import sys
import re
import logging
import warnings
try:
    import tomllib
except ImportError:
    print("Import error: cannot import 'tomllib', python version must be 3.11 or higher!")
    sys.exit(1)

import argparse

from svg2gcode.svg_to_gcode.svg_parser import parse_file
from svg2gcode.svg_to_gcode.compiler import Compiler, interfaces

from svg2gcode import __version__
from svg2gcode.svg_to_gcode import css_color

config_file = os.path.expanduser('~/.config/svg2gcode.toml')

class OnceFilter(logging.Filter):
    """log same messages only once"""
    def __init__(self):
        super().__init__()
        self.logged_messages = set()

    def filter(self, record):
        # Use message string is key
        log_entry = record.getMessage()
        if log_entry in self.logged_messages:
            # duplicate if message in set()
            return False  # Do not log
        self.logged_messages.add(log_entry)
        return True  # Log it

# Set logging global disable flag
##logging.disable(logging.CRITICAL + 1)
# Setup logger, add filter to display  messages only once.
logger = logging.getLogger(__name__)
logger.addFilter(OnceFilter())
logging.basicConfig(format="[%(levelname)s] %(message)s")
logger.setLevel(logging.INFO)


# Set warnings disable flag (use python option -W to enable warnings)
if not sys.warnoptions:
    warnings.simplefilter("ignore")


# Notes:
# - drawing objects (when using Inkscape for example) must be converted to a 'path' to be translated in a gcode sequence
# - images objects should NOT be converted a 'path'

def svg2gcode(args) -> int:
    """
    svg2gcode: convert svg to gcode
    """

    def init_compiler(args):
        # Instantiate a compiler, specifying the interface type and the speed at which the tool should move (for both image drawings and laser cutting).
        # For line drawings 'pass_depth' controls how far down the tool moves after every pass. Set it to 0 if your machine does not support Z axis movement.
        return Compiler(interfaces.Gcode, params={'laser_power':args.cuttingpower,'movement_speed':args.cuttingspeed, 'pixel_size':args.pixelsize,
               'maximum_image_laser_power':args.imagepower, 'image_movement_speed':args.imagespeed, 'fan':args.fan,'rapid_move':args.rapidmove,
               'showimage':args.showimage, 'x_axis_maximum_travel':args.xmaxtravel,'y_axis_maximum_travel':args.ymaxtravel, 'image_noise':args.noise,
               'pass_depth':args.pass_depth, 'laser_mode':"constant" if args.constantburn else "dynamic", 'splitfile':args.splitfile, 'outline':args.outline,
               'pathcut':args.pathcut, 'nofill':args.nofill, 'fillrule':args.fillrule, 'image_poweroffset':args.poweroffset, 'image_overscan':args.overscan,
               'image_showoverscan':args.showoverscan, 'color_coded': args.color_coded,})

    compiler = init_compiler(args)
    compiler.compile_to_file(args.gcode, args.svg, parse_file(args.svg, scale_factor=args.scale, rotate_deg=args.rotate), passes=args.passes, write=not(args.selfcenter or args.origin))

    if args.selfcenter or args.origin:
        if args.selfcenter:
            center = compiler.boundingbox.center()
            center = (round(center[0], compiler.precision), round(center[1], compiler.precision))
            center = (-center[0], -center[1])

            # init compiler again
            compiler = init_compiler(args)

            # now run with origin set to center
            # emit gcode for svg
            compiler.compile_to_file(args.gcode, args.svg, parse_file(args.svg, delta_origin=center, scale_factor=args.scale, rotate_deg=args.rotate), passes=args.passes)
        else:
            # get origin 0,0
            bbox = compiler.boundingbox.get()
            bbox = (round(bbox.lowerleft.x, compiler.precision), round(bbox.lowerleft.y, compiler.precision))
            # set new origin for bbox relative to 0,0
            origin = (-bbox[0] + args.origin[0], -bbox[1] + args.origin[1])

            # init compiler again
            compiler = init_compiler(args)

            # Now compile and set lower left of engrave and cut area bounding box to args origin
            # emit gcode for svg
            compiler.compile_to_file(args.gcode, args.svg, parse_file(args.svg, delta_origin=origin, scale_factor=args.scale, rotate_deg=args.rotate), passes=args.passes)

    return 0

def main() -> int:
    """
    main
    """
    # defaults
    cfg = {
        "pixelsize_default": 0.1,
        "imagespeed_default": 800,
        "cuttingspeed_default": 1000,
        "imagepower_default": 300,
        "poweroffset_default": 0,
        "cuttingpower_default": 850,
        "xmaxtravel_default": 300,
        "ymaxtravel_default": 400,
        "rapidmove_default": 10,
        "noise_default": 0,
        "overscan_default": 0,
        "pass_depth_default": 0,
        "passes_default": 1,
        "rotate_default": 0,
        "outline_default": "",
        "fillrule_default": "nonzero",
        "colorcoded_default": "",
        "constantburn_default": True,
        "fan_default": "off"
    }

    if os.path.exists(config_file):
        with open(config_file, 'rb') as f:
            cfg.update({k + '_default': v for k,v in tomllib.load(f).items()})

    # Define command line argument interface
    parser = argparse.ArgumentParser(description='Convert svg to gcode for GRBL v1.1 compatible diode laser engravers.',
                                     formatter_class=argparse.RawTextHelpFormatter )
    parser.add_argument('svg', type=str, help='svg file to be converted to gcode')
    parser.add_argument('gcode', type=str, help='gcode output file')
    parser.add_argument('--showimage', action='store_true', default=False, help='show b&w converted image' )
    parser.add_argument('--pixelsize', default=cfg["pixelsize_default"], metavar="<default:" + str(cfg["pixelsize_default"])+">",
        type=float, help="pixel size in mm (XY-axis): each image pixel is drawn this size")
    parser.add_argument('--imagespeed', default=cfg["imagespeed_default"], metavar="<default:" + str(cfg["imagespeed_default"])+">",
        type=int, help='image draw speed in mm/min')
    parser.add_argument('--cuttingspeed', default=cfg["cuttingspeed_default"], metavar="<default:" + str(cfg["cuttingspeed_default"])+">",
        type=int, help='cutting speed in mm/min')
    parser.add_argument('--imagepower', default=cfg["imagepower_default"], metavar="<default:" +str(cfg["imagepower_default"])+ ">",
        type=int, help="maximum laser power while drawing an image (as a rule of thumb set to 1/3 of maximum machine power for a 5W laser)")
    parser.add_argument('--poweroffset', default=cfg["poweroffset_default"], metavar="<default:" +str(cfg["poweroffset_default"])+ ">",
        type=int, help="pixel intensity to laser power: shift power range [0-imagepower]")
    parser.add_argument('--cuttingpower', default=cfg["cuttingpower_default"], metavar="<default:" +str(cfg["cuttingpower_default"])+ ">",
        type=int, help="sets laser power while cutting, range [0-maxmachinepower]")
    parser.add_argument('--passes', default=cfg["passes_default"], metavar="<default:" +str(cfg["passes_default"])+ ">",
        type=int, help="Number of passes (iterations) for line drawings, only active when pass_depth is set")
    parser.add_argument('--pass_depth', default=cfg["pass_depth_default"], metavar="<default:" + str(cfg["pass_depth_default"])+">",
        type=float, help="cutting depth in mm for one pass, only active for passes > 1")
    parser.add_argument('--rapidmove', default=cfg["rapidmove_default"], metavar="<default:" + str(cfg["rapidmove_default"])+ ">",
        type=int, help='generate G0 moves between shapes, for images: G0 moves when skipping more than 10mm (default), 0 is no G0 moves' )
    parser.add_argument('--noise', default=cfg["noise_default"], metavar="<default:" +str(cfg["noise_default"])+ ">",
        type=int, help='reduces image noise by not emitting pixels with power lower or equal than this setting')
    parser.add_argument('--overscan', default=cfg["overscan_default"], metavar="<default:" +str(cfg["overscan_default"])+ ">",
        type=int, help="overscan image lines to avoid incorrect power levels for pixels at left and right borders, number in pixels, default off")
    parser.add_argument('--showoverscan', action='store_true', default=False, help='show overscan pixels (note that this is visible and part of the gcode emitted!)' )
    parser.add_argument('--constantburn', action=argparse.BooleanOptionalAction, default=cfg["constantburn_default"], help='default constant burn mode (M3)')
    parser.add_argument('--selfcenter', action='store_true', default=False, help='self center the gcode; (0,0) is at the center of the engrave and cut area, option --origin cannot be used at the same time' )
    parser.add_argument('--origin', default=None, nargs=2, metavar=('origin-x', 'origin-y'),
        type=float, help="set lower left of engrave and cut area to (origin-x,origin-y), option --selfcenter cannot be used at the same time")
    parser.add_argument('--scale', default=None, nargs=2, metavar=('factor-x', 'factor-y'),
        type=float, help="scale svg with (factor-x,factor-y) (default not set)")
    parser.add_argument('--rotate', default=cfg["rotate_default"], metavar="<default:" +str(cfg["rotate_default"])+ ">",
        type=int, help="number of degrees to rotate")
    parser.add_argument('--splitfile', action='store_true', default=False, help='split gcode output of SVG path and image objects' )
    parser.add_argument('--outline', action = 'store', default=cfg["outline_default"], metavar="<default:\"" + str(cfg["outline_default"])+ "\">",
         type = str, help = "\"R<nr> S<nr> F<nr>\": draw outline R<epeat> times using S<power> and F<speed>")
    parser.add_argument('--pathcut', action='store_true', default=False, help='alway cut SVG path objects! (use laser power set with option --cuttingpower)' )
    parser.add_argument('--nofill', action='store_true', default=False, help='ignore SVG fill attribute' )
    parser.add_argument('--fillrule', action = 'store', default=cfg["fillrule_default"], metavar="<default:\"" + str(cfg["fillrule_default"])+ "\">",
         type = str, help = 'set fill rule to [nonzero|evenodd]')
    parser.add_argument('--xmaxtravel', default=cfg["xmaxtravel_default"], metavar="<default:" +str(cfg["xmaxtravel_default"])+ ">",
        type=int, help="machine x-axis lengh in mm")
    parser.add_argument('--ymaxtravel', default=cfg["ymaxtravel_default"], metavar="<default:" +str(cfg["ymaxtravel_default"])+ ">",
        type=int, help="machine y-axis lengh in mm")
    parser.add_argument('--color_coded', action = 'store', default=cfg["colorcoded_default"], metavar="<default:\"" + str(cfg["colorcoded_default"])+ "\">",
         type = str, help = ("set action for path with specific stroke color \"[[color|allothercolors] = [cut|engrave|ignore] *]*\"\n"
                            ', example: --color_coded "black = ignore purple = cut blue = engrave allothercolors = ignore"'))
    parser.add_argument('--fan', action = 'store', default=cfg["fan_default"], metavar="<default:\"" + str(cfg["fan_default"])+ "\">",
         type = str, help = 'set fan [on|on_engrave|on_cut]')
    parser.add_argument('-V', '--version', action='version', version='%(prog)s ' + __version__, help="show version number and exit")

    args = parser.parse_args()

    try:
        if args.color_coded != "":
            if args.pathcut:
                logger.error("options --color_coded and --pathcut cannot be used at the same time, program abort")
                return 1

            # check color_coded argument validity (1)

            # do a full match to validate the syntax
            cc = re.sub(",", '', args.color_coded)
            fm = re.fullmatch("( *[^ ]* *= *(cut|engrave|ignore))+", cc)
            if not fm:
                logger.error(f"syntax error in argument: '--color_coded {args.color_coded}', argument should be similar to: "
                             f"'--color_coded \"black = ignore purple = cut blue = engrave\"'")
                return 1

            cc = fm.group(0)

            # check color_coded argument validity (2)
            pathignore, pathcut, pathengrave = Compiler.color_coded(cc)

            # a path color should be in one set only
            for i in pathignore:
                if i in pathcut or i in pathengrave:
                    logger.error(f"error in argument: '--color_coded \"{args.color_coded}\"' has a path color '{i}' set in multiple categories (cut|engrave|ignore).")
                    return 1
            for i in pathcut:
                if i in pathengrave:
                    logger.error(f"error in argument: '--color_coded \"{args.color_coded}\"' has a path color '{i}' set in multiple categories (cut|engrave|ignore).")
                    return 1

            # check validity of color argument, either "allothercolors" or a valid color value e.g. one of '#hex', 'rgb(', 'rgba(', 'hsl(' and 'hsla(' color schemes.
            for i in pathignore + pathcut + pathengrave:
                if not (i == "allothercolors" or css_color.parse_css_color(i, fallback = False, warning = False)):
                    logger.error(f"error in argument: '--color_coded \"{args.color_coded}\"':")
                    logger.error(f"- invalid color '{i}', color must be of scheme '#hex', 'rgb', 'rgba', 'hsl', 'hsla' or set to 'allothercolors'.")
                    return 1

        if args.origin is not None and args.selfcenter:
            logger.error("options --selfcenter and --origin cannot be used at the same time, program abort")
            return 1

        return svg2gcode(args)

    except KeyboardInterrupt:
        logger.error("svg2gcode aborted!")
        return 1
    except Exception as error:
        logger.error(error)
        return 1

if __name__ == '__main__':
    sys.exit(main())
