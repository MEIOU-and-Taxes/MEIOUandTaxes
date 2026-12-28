# Runs at the end of apply_scripts.py, changes only build/.
#
# For every [Name] on screen the game searches the list of all defined texts from the top, every frame, so a text far
# down the list costs FPS for as long as it is shown. This
#  - leaves out the number formats of 00-locs.txt that nothing uses (keys_2 writes them for every key)
#  - moves the defined texts of the interface's text boxes to 00-0_first.txt, which loads before all other files
import os, re, glob
from concurrent.futures import ThreadPoolExecutor

FIRST = '00-0_first.txt'
NO_TEXTS = [ 'gfx', 'history', 'map', 'music', 'sound', os.path.join( 'common', 'countries' ), os.path.join( 'common', 'units' ) ] # thousands of files that never name a defined text
py_text = re.compile( r'\bdefined_text\s*=\s*\{' )
py_name = re.compile( r'\bname\s*=\s*"?([^\s"{}]+)' )
py_lockey = re.compile( r'\blocalisation_key\s*=\s*"?([^\s"{}]+)' )
py_loc = re.compile( r'^\s*([^\s:#]+):\d*\s*"(.*)"', re.M )
py_box = re.compile( r'\binstantTextBoxType\s*=\s*\{', re.I )
py_token = re.compile( r'[{}#"]' )

def read( path, encoding='latin-1' ):
	with open( path, encoding=encoding, errors='replace', newline='' ) as f:
		return f.read()

def write( path, text ):
	if os.path.exists( path ):
		os.remove( path ) # linked files: never write into src
	with open( path, 'w', encoding='latin-1', newline='' ) as f:
		f.write( text )

def block_end( text, i ):
	depth = 1
	while depth:
		m = py_token.search( text, i )
		i = m.end()
		if m[0] == '{':
			depth += 1
		elif m[0] == '}':
			depth -= 1
		elif m[0] == '#':
			i = text.find( '\n', i )
			if i < 0:
				i = len( text )
		else:
			i = text.index( '"', i ) + 1
	return i

def blocks( text, start ):
	i = 0
	while True:
		m = start.search( text, i )
		if not m:
			return
		if '#' in text[text.rfind( '\n', 0, m.start() ) + 1:m.start()]:
			i = m.end()
			continue
		i = block_end( text, m.end() )
		yield m.start(), i

def words_in_brackets( text ):
	return [ w for m in re.findall( r'\[([^\]\[\n]{1,200})\]', text ) for w in re.findall( r'[\w\-]+', m ) ]

def text_files( build ):
	skip = { os.path.join( build, d ) for d in NO_TEXTS }
	for folder, folders, names in os.walk( build ):
		folders[:] = [ d for d in folders if os.path.join( folder, d ) not in skip ]
		for name in names:
			if name.endswith( ( '.txt', '.yml', '.gui' ) ) and '00-POP_Init' not in name:
				yield os.path.join( folder, name )

def read_text( path ):
	return path, read( path, 'utf-8-sig' if path.endswith( '.yml' ) else 'latin-1' )

def order_texts( build='build' ):
	print( 'Ordering defined texts...' )
	folder = os.path.join( build, 'customizable_localization' )
	files = { f: read( f ) for f in sorted( glob.glob( os.path.join( folder, '*.txt' ) ) ) }
	parts = { f: [ ( a, b, py_name.search( t, a )[1] ) for a, b in blocks( t, py_text ) ] for f, t in files.items() }
	texts = {}
	for f in files:
		for a, b, name in parts[f]:
			texts.setdefault( name, files[f][a:b] )

	loc = {}
	used = set()
	built = [] # names a script puts together: GV_$key$
	with ThreadPoolExecutor() as pool: # opening a file can take long, waiting for several at once does not
		for path, text in pool.map( read_text, text_files( build ) ):
			if path.endswith( '_l_english.yml' ):
				loc.update( py_loc.findall( text ) )
			if os.path.basename( path ) == '00-locs_l_english.yml':
				continue # the formats' own texts
			used.update( words_in_brackets( text ) )
			for m in re.findall( r'\[([^\]\[\n]*\$[^\]\[\n]*)\]', text ):
				for w in re.findall( r'[\w$\-]*\$[\w$\-]*', m ):
					if re.sub( r'\$\w*\$|\$', '', w ):
						built.append( re.compile( re.sub( r'\\\$\w*\\\$', '.*', re.escape( w ) ) ) )

	# number formats in use, with the formats those are made of
	alive = { n for n in texts if n in used or not n.startswith( 'GV' ) or any( p.fullmatch( n ) for p in built ) }
	todo = list( alive )
	while todo:
		for key in py_lockey.findall( texts[todo.pop()] ):
			for n in words_in_brackets( loc.get( key, '' ) ):
				if n in texts and n not in alive:
					alive.add( n )
					todo.append( n )

	# texts of the interface's text boxes, in the order they are met: a box shows the loc key of its own name
	first = {}
	seen = set()
	def show( key ):
		if key in seen or key not in loc:
			return
		seen.add( key )
		for part in re.findall( r'\[[^\]\[]+\]|\$[\w.\-]+\$', loc[key] ):
			if part[0] == '$':
				show( part[1:-1] )
				continue
			for n in ( part[1:-1], part[1:-1].split( '.' )[-1] ):
				if n in texts and n not in first:
					first[n] = True
					for k in py_lockey.findall( texts[n] ):
						show( k )
	guis = sorted( glob.glob( os.path.join( build, 'interface', '*.gui' ) ), key=lambda p: ( os.path.basename( p ) != 'topbar.gui', os.path.basename( p ) != 'provinceview.gui', p ) )
	for path in guis:
		text = read( path )
		for a, b in blocks( text, py_box ):
			name = py_name.search( text, a, b )
			if name:
				show( name[1] )

	for f, t in files.items():
		out = []
		last = 0
		for a, b, name in parts[f]:
			if name in first or name not in alive:
				out.append( t[last:a] )
				last = b
		if last:
			write( f, ''.join( out ) + t[last:] )
	write( os.path.join( folder, FIRST ), '\n'.join( texts[n] for n in first ) + '\n' )
	print( f'{len(texts)} defined texts: {len(first)} of the interface first, {len(texts) - len(alive)} unused number formats left out' )

if __name__ == '__main__':
	order_texts()
