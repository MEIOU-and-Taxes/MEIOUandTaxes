#!/usr/bin/env python -i

# Paradox file parsers and utilities for loading EU4 province sizes and positions
# by seboden 2017

event_structure = """
country_event = {
    id = distance_calc.%d
    title = no_localisation
    desc = no_localisation
    picture = MEIOU_AND_TAXES_eventPicture

    is_triggered_only = yes
    hidden = yes

    immediate = {%s
    }

    option = {
        name = no_localisation
    }
}
"""

import os
import sys
import math

def parse_line(line):
    s = line.strip()
    ss = s.split('"')
    tokens = []
    for i,sss in enumerate(ss):
        if i%2==0:
            sss = sss.replace("="," = ").replace("{"," { ").replace("}"," } ")
            if "#" in sss:
                sss = sss.split("#")[0]
                tokens.extend(sss.split())
                return tokens
            tokens.extend(sss.split())
        else:
            tokens.append('"%s"' % sss)
    return tokens

def parse_file(fn):
    def update(dic, new):
        if isinstance(new, dict):
            new = new.items()
        for key, val in new:
            if key not in dic:
                dic[key] = val
            elif isinstance(dic[key], list):
                dic[key].append(val)
            else:
                dic[key] = [dic[key], val]
    d = {}
    names = []
    stack = [(d,"")]
    tokens = []
    key = ""
    with open(fn,"rb") as f:
        ff = f.read()
        fff = ff.decode("iso-8859-1")
        for line in fff.splitlines():
            tokens += parse_line(line)
        for token in tokens:
            if token == "=":
                key = names.pop()
            elif token == "{":
                dd = {}
                update(stack[-1][0], {key: dd})
                stack.append((dd,key))
                key = ""
            elif token == "}":
                if len(stack[-1][0]):
                    update(stack.pop()[0], [(n,n) for n in names])
                else:
                    k = stack.pop()[1]
                    stack[-1][0][k] = []
                    update(stack[-1][0], [(k,n) for n in names])
                names = []
            else:
                names.append(token)
                if key:
                    update(stack[-1][0], {key: names.pop()})
                    key = ""
    return d

def SetCoordToProv(image, colorToProv):
    return {(x, y):colorToProv[image.getpixel((x, y))] for x in range(image.width) for y in range(image.height)}

def SetColorToProv(defnt):
    colorToProv = {}
    lines = defnt.readlines()
    
    for line in lines[1:]:
        l = line.decode("latin-1").split(";")
        colorToProv[(int(l[1]), int(l[2]), int(l[3]))] = int(l[0])

    return colorToProv

def get_provgroup(f, op):
    for group in f:
        if len(f[group]) > 0:
            op[f[group][0]] = f[group][0:]

def calc_provgroup(f, n):
    ind = 0

    output1 = '%sgroup = {\n\t' % n
    output2 = ''
        
    for item in f:
        ind += 1

        output1 += '%s ' % item
        output2 += '%s_%d = {\n\t' % (n, ind)

        for prov in f[item]:
            output2 += '%s ' % prov

        output2 += '\n}\n'

    output1 += '\n}\n\n'

    return output1, output2

def calc_partgroup(f, ff, n, nn):
    ind = 0

    output = ''
        
    for item in f:
        ind += 1
                
        output += '%s_%d_%s = {\n\t' % (n, ind, nn)
       
        for prov in f[item]:
            for center in ff:
                if prov == center:
                    output += '%s ' % prov

                    break

        output += '\n}\n'

    return output

def add_provgroup(path, sea_prov):
    r = parse_file(os.path.join(path, 'region.txt'))
    a = parse_file(os.path.join(path, 'area.txt'))
    s = parse_file(os.path.join(path, 'superregion.txt'))
    c = parse_file(os.path.join(path, 'continent.txt'))

    for region in r:
        if region == 'valhalla_region' or region == 'adventure_region':
            r[region] = []
    
    for region in r:
        if 'areas' in r[region]:
            tl = []
                        
            for area in r[region]['areas']:
                if int(a[area][0]) in sea_prov:
                    tl = []
                                        
                    break
                tl.extend(a[area])
                                
            r[region] = list(tl)
        else:
            r[region] = []

    for sr in s:
        tl = []

        for region in s[sr]:
            tl.extend(r[region])

        s[sr] = list(tl)

    for cont in c:
        if cont == 'new_world' or cont == 'island_check_provinces' or cont == 'antarctica':
            c[cont] = []

    region = {}
    superregion = {}
    cont = {}

    get_provgroup(r, region)
    get_provgroup(s, superregion)
    get_provgroup(c, cont)
        
    with open(os.path.join(path, "provincegroup.txt"), encoding='ISO-8859-1') as ff:
        t = ff.read()
        t = t[:t.find('portgroup')].rstrip('\n\t ') + '\n\n'
        portgroup = 'portgroup = {\n'
        
        i = 0

        for port in sea_prov:
            if i == 0:
                portgroup += '\t'
                                    
            portgroup += '%d ' % port

            i += 1

            if i == 20:
                i = 0

                portgroup += '\n'

        portgroup += '\n}\n\n'

        regiongroup, regionpart = calc_provgroup(region, 'region')
        srgroup, srpart = calc_provgroup(superregion, 'sr')
        contgroup, contpart = calc_provgroup(cont, 'cont')

        contregion = calc_partgroup(cont, region, 'cont', 'region')
        
        with open(os.path.join(path, "provincegroup.txt"), 'w', encoding='ISO-8859-1') as fff:
            fff.write('%s%s%s%s%s%s%s%s' % (t, portgroup, regiongroup, srgroup, contgroup, srpart, contpart, contregion))

def mapjoin(path):
    return os.path.join('map', path)

def scale_colors(fn, width):
    """Colours of a temperature scale as its map paints them, from left to right. The scale is drawn 10 % darker than
    the map and dithered, so take the mean of each column and brighten it"""
    from PIL import Image
    import numpy as np
    strip = np.asarray(Image.open(fn).convert('RGB'))[:, :width].mean(axis=0) / 0.9
    return [tuple(min(255., c) for c in rgb) for rgb in strip.tolist()]

# CE only: fitted longitude scale; Braun inverse uses the same northing
# calibration as map_distortion. Half-radius Cartesian vectors avoid overflow.
ce_longitude_origin = 2636.155231
ce_longitude_pixels_per_degree = 15.644614

def ce_xyz(x, y, height):
    x, y = float("%.3f" % x), float("%.3f" % y)
    lon = math.radians((x - ce_longitude_origin) / ce_longitude_pixels_per_degree)
    lat = 2.0 * math.atan(math.radians((equator - (height - y)) / pixels_per_degree) / 2.0)
    r = ce_longitude_pixels_per_degree * 180.0 / math.pi / 2.0
    return (r * math.cos(lat) * math.cos(lon), r * math.cos(lat) * math.sin(lon), r * math.sin(lat))

def ce_geometry_fields(prov, height, city_or_sea, port=None):
    # Adventure (5154) is Humanity's reserved calculation province, not a CE node.
    if prov == 5154:
        return ""
    def field(key, value):
        return " set_key = { lhs = %s value = %.3f }" % (key, value)
    xyz = ce_xyz(*city_or_sea, height)
    result = "".join(field("CE_Geo" + axis, val) for axis, val in zip("XYZ", xyz))
    result += " set_province_flag = CE_GeoReady"
    if port is not None:
        if tuple(port) in ((6.0, 6.0), (0.0, 0.0)):
            result += " set_province_flag = CE_GeoNoPort"
            result += "".join(field("CE_GeoPort" + axis, 0.0) for axis in "XYZ")
            result += field("CE_GeoPortDistance", 0.0)
        else:
            pxyz = ce_xyz(*port, height)
            result += " clr_province_flag = CE_GeoNoPort"
            result += "".join(field("CE_GeoPort" + axis, val) for axis, val in zip("XYZ", pxyz))
            r = ce_longitude_pixels_per_degree * 180.0 / math.pi
            half_chord = math.sqrt(sum((a-b)**2 for a,b in zip(xyz, pxyz)))
            result += field("CE_GeoPortDistance", 2.0*r*math.asin(min(1.0, half_chord/r)))
    return result

def province_stats(path="", compute_from_map=True, prov_per_event=500):
    """The compute_from_map option is computationally intensive, but corrects the distortion of province sizes by the map projection;
     it also computes all river connections between provinces 
     prov_per_event specifies how many provinces are set per setup event"""
    
    comment = """namespace = distance_calc
# Event to set the size (in pixels)  and coordinates of all provinces as variables;
# also save the square root of the size as an approximation of distance and travel times;
# also save all river_connections as province_flags ("river_province" and "river_to_####")"""
    
    default_map = parse_file(os.path.join(path, "default.map"))
    positions = parse_file(os.path.join(path, "positions.txt"))
    climate = parse_file(os.path.join(path, "climate.txt"))
    
    provnumber = int(default_map["max_provinces"])
    provcolor = {}
    with open(os.path.join(path, "definition.csv"), 'rb') as f:
        lines = f.readlines()
        for line in lines[1:]:
            l = line.decode("latin-1").split(";")
            provcolor[int(l[0])] = (int(l[1]), int(l[2]), int(l[3]))
    
    from PIL import Image
    
    mapimage = Image.open(os.path.join(path, "provinces.bmp"))
    if mapimage.size != (5632, 2304):
        raise ValueError("Refit CE geographic calibration for a different map size")
    colorsize = {rgb: count for count, rgb in mapimage.getcolors(256**3)}
    
    riverconnections = {}

    coordToProv = SetCoordToProv(Image.open(mapjoin('provinces.bmp')), SetColorToProv(open(mapjoin('definition.csv'), 'rb')))

    # Environmental rasters must average physical surface area, not projected
    # pixel counts. Reuse the same Braun weights as province area (one column).
    row_area_weights = map_distortion(mapimage.height, 1)[:, 0].tolist()

    soilLst = [[0, 0] for i in range(int(parse_file(mapjoin('default.map'))['max_provinces']) + 1)]
    heatAvgLst = [[0, 0] for i in range(int(parse_file(mapjoin('default.map'))['max_provinces']) + 1)]
    heatDailyLst = [[0, 0] for i in range(int(parse_file(mapjoin('default.map'))['max_provinces']) + 1)]
    heatSeasonalLst = [[0, 0] for i in range(int(parse_file(mapjoin('default.map'))['max_provinces']) + 1)]
    rainLst = [[0, 0] for i in range(int(parse_file(mapjoin('default.map'))['max_provinces']) + 1)]
    inunLst = [[0, 0] for i in range(int(parse_file(mapjoin('default.map'))['max_provinces']) + 1)]

    with Image.open('soil.png') as img:
        if img.size != mapimage.size:
            raise ValueError("Environmental raster soil.png is not aligned to provinces.bmp")
        for y in range(img.height):
            area_weight = row_area_weights[y]
            for x in range(img.width):
                pxl = img.getpixel((x, y))

                soilLst[coordToProv[(x, y)]][0] += (pxl / 7) * area_weight
                soilLst[coordToProv[(x, y)]][1] += area_weight

    rgb2temp = dict()

    for x, rgb in enumerate(scale_colors('AverageRange.png', 1248)):
        rgb2temp[rgb] = x * 51 / 1248 - 20

    rgbs = [i for i in rgb2temp]
    
    with Image.open('AvgTemp.png') as img:
        if img.size != mapimage.size:
            raise ValueError("Environmental raster AvgTemp.png is not aligned to provinces.bmp")
        for y in range(img.height):
            area_weight = row_area_weights[y]
            for x in range(img.width):
                pxl = img.getpixel((x, y))

                if pxl in rgb2temp:
                    heatAvgLst[coordToProv[(x, y)]][0] += (rgb2temp[pxl]) * area_weight
                    heatAvgLst[coordToProv[(x, y)]][1] += area_weight
                elif pxl != (0, 0, 0):
                    mn = [(rgb[0] - pxl[0])**2 + (rgb[1] - pxl[1])**2 + (rgb[2] - pxl[2])**2 for rgb in rgbs]
                    rgb2temp[pxl] = rgb2temp[rgbs[mn.index(min(mn))]]
                    
                    heatAvgLst[coordToProv[(x, y)]][0] += (rgb2temp[pxl]) * area_weight
                    heatAvgLst[coordToProv[(x, y)]][1] += area_weight

    rgb2temp2 = dict()

    for x, rgb in enumerate(scale_colors('DailyRange.png', 2004)):
        rgb2temp2[rgb] = x * 20 / 2004

    rgbs2 = [i for i in rgb2temp2]
    
    with Image.open('DailyTemp.png') as img:
        if img.size != mapimage.size:
            raise ValueError("Environmental raster DailyTemp.png is not aligned to provinces.bmp")
        for y in range(img.height):
            area_weight = row_area_weights[y]
            for x in range(img.width):
                pxl = img.getpixel((x, y))

                if pxl in rgb2temp2:
                    heatDailyLst[coordToProv[(x, y)]][0] += (rgb2temp2[pxl]) * area_weight
                    heatDailyLst[coordToProv[(x, y)]][1] += area_weight
                elif pxl != (0, 0, 0):
                    mn = [(rgb[0] - pxl[0])**2 + (rgb[1] - pxl[1])**2 + (rgb[2] - pxl[2])**2 for rgb in rgbs2]
                    rgb2temp2[pxl] = rgb2temp2[rgbs2[mn.index(min(mn))]]
                    
                    heatDailyLst[coordToProv[(x, y)]][0] += (rgb2temp2[pxl]) * area_weight
                    heatDailyLst[coordToProv[(x, y)]][1] += area_weight

    rgb2temp3 = dict()

    for x, rgb in enumerate(scale_colors('SeasonalRange.png', 2061)):
        rgb2temp3[rgb] = x * 58 / 2061

    rgbs3 = [i for i in rgb2temp3]
    
    with Image.open('SeasonalTemp.png') as img:
        if img.size != mapimage.size:
            raise ValueError("Environmental raster SeasonalTemp.png is not aligned to provinces.bmp")
        for y in range(img.height):
            area_weight = row_area_weights[y]
            for x in range(img.width):
                pxl = img.getpixel((x, y))

                if pxl in rgb2temp3:
                    heatSeasonalLst[coordToProv[(x, y)]][0] += (rgb2temp3[pxl]) * area_weight
                    heatSeasonalLst[coordToProv[(x, y)]][1] += area_weight
                elif pxl != (0, 0, 0):
                    mn = [(rgb[0] - pxl[0])**2 + (rgb[1] - pxl[1])**2 + (rgb[2] - pxl[2])**2 for rgb in rgbs3]
                    rgb2temp3[pxl] = rgb2temp3[rgbs3[mn.index(min(mn))]]
                    
                    heatSeasonalLst[coordToProv[(x, y)]][0] += (rgb2temp3[pxl]) * area_weight
                    heatSeasonalLst[coordToProv[(x, y)]][1] += area_weight
    
    img = Image.open('RainfallScale_simple.png')
    rgb2temp4 = dict()
    
    y = 124
    
    for x in range(26, 1518):
        rgb2temp4[img.getpixel((x, y))] = (x - 26) / 1491

    rgbs4 = [i for i in rgb2temp4]
    
    
    with Image.open('Rainfall_simple.png') as img:
        if img.size != mapimage.size:
            raise ValueError("Environmental raster Rainfall_simple.png is not aligned to provinces.bmp")
        for y in range(img.height):
            area_weight = row_area_weights[y]
            for x in range(img.width):
                pxl = img.getpixel((x, y))

                if pxl in rgb2temp4:
                    rainLst[coordToProv[(x, y)]][0] += (rgb2temp4[pxl]) * area_weight
                    rainLst[coordToProv[(x, y)]][1] += area_weight
                elif pxl != (0, 0, 0):
                    mn = [(rgb[0] - pxl[0])**2 + (rgb[1] - pxl[1])**2 + (rgb[2] - pxl[2])**2 for rgb in rgbs4]
                    rgb2temp4[pxl] = rgb2temp4[rgbs4[mn.index(min(mn))]]
                    
                    rainLst[coordToProv[(x, y)]][0] += (rgb2temp4[pxl]) * area_weight
                    rainLst[coordToProv[(x, y)]][1] += area_weight
    
    with Image.open('inundation.png') as img:
        if img.size != mapimage.size:
            raise ValueError("Environmental raster inundation.png is not aligned to provinces.bmp")
        for y in range(img.height):
            area_weight = row_area_weights[y]
            for x in range(img.width):
                pxl = img.getpixel((x, y))
                
                if pxl == 3:
                    inunLst[coordToProv[(x, y)]][0] += (1.5) * area_weight
                elif pxl == 2:
                    inunLst[coordToProv[(x, y)]][0] += (1.5) * area_weight
                elif pxl == 1:
                    inunLst[coordToProv[(x, y)]][0] += (1) * area_weight
                inunLst[coordToProv[(x, y)]][1] += area_weight
                    
    soilLst = [total / area if area > 0 else 0 for total, area in soilLst]
    heatAvgLst = [total / area if area > 0 else 0 for total, area in heatAvgLst]
    heatSeasonalLst = [total / area if area > 0 else 0 for total, area in heatSeasonalLst]
    heatDailyLst = [total / area if area > 0 else 0 for total, area in heatDailyLst]
    rainLst = [total / area if area > 0 else 0 for total, area in rainLst]
    inunLst = [total / area if area > 0 else 0 for total, area in inunLst]
    
    if compute_from_map:
        import numpy as np
        colorprov = {rgb: prov for prov, rgb in provcolor.items()}
        provmap = np.array([colorprov[rgb] for rgb in mapimage.getdata()]).reshape((mapimage.height, mapimage.width))
        distortionmap = map_distortion(mapimage.height, mapimage.width)

            
    provinces = [p for p in range(1,provnumber) if (str(p) not in default_map["only_used_for_random"])]
    land_provinces = [p for p in provinces if (str(p) not in default_map["sea_starts"]) and
                        (str(p) not in default_map["lakes"])]
    positions_d = { prov:(float(positions[str(prov)]['position'][0]), float(positions[str(prov)]['position'][1]), 
                             float(positions[str(prov)]['position'][6]), float(positions[str(prov)]['position'][7]))
                       for prov in land_provinces }
    wasteland = [int(prov) for prov in climate['impassable']]
    sea_provinces = [p for p in provinces if (str(p) in default_map["sea_starts"] and (not str(p) in wasteland) and (str(p) not in default_map["lakes"]))]
    filtered_provs = [p for p in provinces if (str(p) not in climate['impassable']) and (str(p) not in default_map["lakes"])]

    s = ""
    text = comment
    latitude = longitude = 0
    stats=[]
    for i,prov in enumerate(filtered_provs): #or just land_provinces?
        if compute_from_map:
            provmask = provmap==prov
            size = distortionmap[provmask].sum()
            try:
                latitudes = provmask.sum(axis=1)
                latitude = float(np.average(np.arange(len(latitudes)), weights=latitudes))
                longitudes = provmask.sum(axis=0)
                longitude = float(np.average(np.arange(len(longitudes)), weights=longitudes))
            except ZeroDivisionError:
                latitude = longitude = 0
        else:
            try:
                color = provcolor[prov]
                size = colorsize[color]
                pos = positions[str(prov)]["position"]
                longitude = float(pos[0])
                latitude  = float(pos[1])
            except KeyError:
                size = 0
                latitude = longitude = 0
        
        coords = ""
        port = ""
        portdist = ""
        seazone = ""
        soil = ""
        heatAvg = ""
        heatSeasonal = ""
        heatDaily = ""
        rain = ""
        inun = ""
        cegeo = ""
                
        prov_id = " set_key = { lhs = ID_Prov value =%4d }" % (prov)
        if prov in land_provinces:
            coords = " set_key = { lhs = Coord_X value = %.3f } set_key = { lhs = Coord_Y value = %.3f }" % (positions_d[prov][0], positions_d[prov][1])
            port = " set_key = { lhs = Coord_PortX value = %.3f } set_key = { lhs = Coord_PortY value = %.3f }" % (positions_d[prov][2], positions_d[prov][3])
            portdist = " set_key = { lhs = Land_PPort value = %.3f }" % math.sqrt((positions_d[prov][0] - positions_d[prov][2])**2 + (positions_d[prov][1] - positions_d[prov][3])**2)
            cegeo = ce_geometry_fields(prov, mapimage.height, positions_d[prov][:2], positions_d[prov][2:])
            soil = ' set_key = { lhs = Land_Soil value = %.3f }' % soilLst[prov]
            heatAvg = ' set_key = { lhs = Land_AvgTemp value = %.3f }' % heatAvgLst[prov]
            heatSeasonal = ' set_key = { lhs = Land_SeasonalTemp value = %.3f }' % heatSeasonalLst[prov]
            heatDaily = ' set_key = { lhs = Land_DailyTemp value = %.3f }' % heatDailyLst[prov]
            rain = ' set_key = { lhs = Land_Rain value = %.3f }' % rainLst[prov]
            inun = ' set_key = { lhs = Land_Inundation value = %.3f }' % inunLst[prov]
        elif str(prov) in default_map["sea_starts"]:
            seazone = " set_key = { lhs = Coord_SeaX value = %.3f } set_key = { lhs = Coord_SeaY value = %.3f }" % (longitude, mapimage.height - latitude)
            # Alternate mode latitude is already an engine y coordinate.
            cegeo = ce_geometry_fields(prov, mapimage.height, (longitude, mapimage.height - latitude if compute_from_map else latitude))
                        
        stats.append([prov, size, latitude, longitude])
        
        sizes  = " set_key = { lhs = Land_PSize value = %6d } set_key = { lhs = Land_PRad value = %.3f }" % (max(1, size), max(0.001, (size/3.1415)**0.5))
        
                            
        s += "\n\t\t%4d = {%s%s%s%s%s%s%s%s%s%s%s%s%s  }" % (prov, prov_id, coords, port, portdist, seazone, sizes, soil, heatAvg, heatSeasonal, heatDaily, rain, inun, cegeo)

        if (i % prov_per_event == prov_per_event - 1) or i == len(filtered_provs)-1:
            eventid = int(i/prov_per_event) + 1
            if i<len(filtered_provs)-1:
                s += "\n\t\tcountry_event = { id = distance_calc.%d }" % ( eventid + 1 )
                
            text += event_structure % (eventid, s)
            s = ""

    add_provgroup(path, sea_provinces)

    
            
    return text, stats


equator = 1297.221140           # pixel row of the equator
pixels_per_degree = 15.637686   # at the equator

def map_distortion(height, width):
    "relative true area of each pixel; the map is a Braun stereographic cylindrical projection"
    from numpy import arange, repeat, cos, arctan, pi
    def braunReverse(y):
        return 2. * arctan(y/2.)
    
    scale = pi / (180. * pixels_per_degree)
    y = (equator - arange(height)) * scale
    phi = braunReverse(y)
    distortion = cos(phi) * cos(phi/2.)**2
    return repeat(distortion.reshape((1,-1)), width, axis=0).T

"""
def build_tree(path="", text={}):
    superregion = parse_file(os.path.join(path, "map", "superregion.txt"))
    region = parse_file(os.path.join(path, "map", "region.txt"))
    area = parse_file(os.path.join(path, "map", "area.txt"))
    tree = {}
    for sr in superregion.keys():
        s = []
        for re in superregion[sr]:
            for ar in region[re]["areas"]:
                s.append( (len(area[ar]), ar, re, ", ".join([repr(f) for f in text if ar in text[f]])) )
        tree[sr] = sorted(s,key=lambda i:i[0],reverse=True)
    return tree
    
def load_text(path=""):
    import glob
    text = {}
    files = glob.glob(os.path.join(path, "events", "*")) + glob.glob(os.path.join(path, "decisions", "*")) + glob.glob(os.path.join(path, "missions", "*"))
    for fn in files:
        with open(fn,"rb") as f:
            ff = f.read()
            text[fn] = ff.decode("iso-8859-1")
    return text
    
def show(tree):
    s = []
    for sr in tree:
        stat = [0.]*20
        ss = ""
        for ar in tree[sr]:
            stat[int(ar[0])]+=1
            ss += "\tProvs = %2d  %-20s %-20s Refs: %s\n" % ar
        mean = sum([stat[i]*i for i in range(20)])/sum(stat)
        s.append((mean,"Subcontinent = %s\tAvg. Prov/Area = %g\n" % (sr, mean) + ss))
    return "".join([ss[1]for ss in sorted(s,key=lambda i:i[0],reverse=True)])
"""

if __name__ == "__main__":
    import winsound
    path = ""
    with open(os.path.join(path,"events","00-Province_Setup.txt"),"w") as f:
        text, stats = province_stats(os.path.join(path, "map"), compute_from_map=True, prov_per_event=500)
        f.write(text)

    winsound.Beep(440, 500)
    winsound.Beep(440, 500)

    sys.stdout.write("Finished")
