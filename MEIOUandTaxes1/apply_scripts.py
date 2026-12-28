import os, sys, re, glob, shutil, time, multiprocessing, runpy, marshal
import order_texts

os.chdir(os.path.dirname(os.path.abspath(__file__)))
print("Working directory:", os.getcwd())

__all__ = [ 'compile' ]

py_block = re.compile('\\#.*\".*?\".*')
py_string = re.compile('\".*?\"')
py_string2 = re.compile('#.*')
py_string3 = re.compile('(\\[\\[[\\w&$]*\\]|\\^\\^[\\w&$]*\\^|[\\>\\<\\!\\=]+|[\\{\\}\\]^])')

script_build_path = 'build_workspace'

def parse_block(block):
	block = py_block.sub('', block)
	strings = py_string.findall(block)
	block = py_string.sub(' %s ', block)
	block = py_string2.sub('\n', block)
	block = py_string3.sub(r' \1 ', block)
	block = block.strip()

	if block:
		block = re.split('\\s+', block)

		if strings:
			i = 0

			for ii in range(len(block)):
				if block[ii] == '%s':
					block[ii] = strings[i]

					i += 1

		return block
	else:
		return []

def parse_file(path):
	try:
		return _parse_file(path)
	except Exception as e:
		raise RuntimeError(f'{path}: {type(e).__name__}: {e}') from e

def _parse_file(path):
	with open(path, encoding='ISO-8859-1') as f:
		file = list()
		stack = [file]
		rhs = False
	
		for token in parse_block(f.read()):
			if token == '=' or token == '>' or token == '<' or token == '>=' or token == '<=' or token == '==' or token == '!=':
				rhs = True

				stack[-1][-1] = [stack[-1][-1], token]
				stack.append(stack[-1][-1])
			elif token == '{':
				stack[-1].append(list())

				if rhs:
					rhs = False
					
					stack.append(stack.pop()[-1])
				else:
					stack.append(stack[-1][-1])
			elif token == '}' or token == ']' or token == '^':
				stack.pop()
			elif '[[' in token or '^^' in token:
				stack[-1].append([token[1:], list()])
				stack.append(stack[-1][-1][1])
			else:
				stack[-1].append(token)

				if rhs:
					rhs = False

					stack.pop()

		return file

def apply_macro(file, macros, check=[False]):
	out = list()
	
	for f in file:
		if f and type(f) == type(list()):
			if f[0].count('^') == 2:
				check[0] = True
				
				name = f[0][1:-1]

				for foo in [expand_macro(f[1], f'&{name}&', item) for item in macros[name]]:
					out.extend(foo)
			else:
				out.append(apply_macro(f, macros, check))
		else:
			out.append(f)

	return out

def expand_macro(content, name, item):
	out = list()

	for c in content:
		if type(c) == type(list()):
			out.append(expand_macro(c, name, item))
		else:
			out.append(c.replace(name, item))

	return out
						
def apply_script(file, scripts, done):
	out = list()

	for f in file:
		if f[0] in scripts:
			content = expand_script(f[0], [] if f[2] == 'yes' or f[2] == 'no' else f[2], scripts, done)
			
			if f[2] == 'no':
				out.append(['NOT', '=', content])
			else:
				out.extend(content)
		elif type(f[2]) != type(list()) or not f[2] or type(f[2][0]) != type(list()):
			out.append(f)
		else:
			out.append([f[0], f[1], apply_script(f[2], scripts, done)])
			
	return out

# the content of a script with everything in it expanded. The same call always gives the same content, so it is only
# worked out once per file and shared from then on: nothing may change these lists afterwards
def expand_script(name, paras, scripts, done):
	key = (name, str(paras))
	if key not in done:
		done[key] = apply_script(apply_paras(scripts[name], paras), scripts, done)
	return done[key]

def apply_paras(script, paras):
	out = list()

	if len(script) and all(type(part) == str and part != '=' for part in script):
		script = ' '.join(script)
		for para in paras:
			script = script.replace(f'${para[0]}$', para[2])
		return [script]

	for section in script:
		if '[' in section[0]:
			for para in paras:
				if section[0][1:-1] == para[0]:
					out.extend(apply_paras(section[1], paras))

					break
		else:
			outout = list()
			
			for part in section[:2]:
				if '$' in part:
					foo = str(part)
					
					for para in paras:
						foo = foo.replace(f'${para[0]}$', para[2])

					outout.append(foo)
				else:
					outout.append(part)

			if type(section[2]) != type(list()):
				if '$' in section[2]:
					foo = str(section[2])
					
					for para in paras:
						foo = foo.replace(f'${para[0]}$', para[2])

					outout.append(foo)
				else:
					outout.append(section[2])
			else:
				outout.append(apply_paras(section[2], paras))

			out.append(outout)
				
	return out

def reconstruct(file, t=''):
	txt = ''

	for f in file:
		if f:
			if len(f) == 3 and type(f[0]) != type(list()) and type(f[1]) != type(list()):
				if type(f[2]) == type(list()):
					tail = ''
						
					if f[2]:
						if type(f[2][0]) != type(list()):
							tail = ' '.join(f[2])
						else:
							tail = '\n%s%s' % (reconstruct(f[2], t + '\t'), t)

					txt += '%s%s %s { %s}\n' % (t, f[0], f[1], tail)
				else:
					txt += '%s%s %s %s\n' % (t, f[0], f[1], f[2])
			elif len(f) == 2 and type(f[0]) != type(list()):
				txt += '%s[%s\n%s%s]\n' % (t, f[0], reconstruct(f[1], t + '\t'), t)

	return txt

def reconstruct_compressed(file):
	txt = ''

	for f in file:
		if f:
			if len(f) == 3 and type(f[0]) != type(list()) and type(f[1]) != type(list()):
				if type(f[2]) == type(list()):
					tail = ''
						
					if f[2]:
						if type(f[2][0]) != type(list()):
							tail = ' '.join(f[2])
						else:
							tail = '%s' % (reconstruct_compressed(f[2]))

					txt += '%s%s{%s}' % (f[0], f[1], tail)
				else:
					txt += '%s%s%s ' % (f[0], f[1], f[2])
			elif len(f) == 2 and type(f[0]) != type(list()):
				txt += '[%s%s]' % (f[0], reconstruct_compressed(f[1]))

	return txt

def apply_script_to_decision(file, scripts, done):
	out = list()

	for decisions in file:
		foo = [decisions[0], decisions[1], []]
		
		for decision in decisions[2]:
			foo[2].append([decision[0], decision[1], apply_script(decision[2], scripts, done)])

		out.append(foo)

	return out

noinline = [
	os.path.join('src', 'common', 'scripted_effects', 'SYS-ProdSort.txt'),
]

scripts = dict()
def load_scripts():
	for path in glob.iglob(os.path.join('src', 'common', 'scripted_effects', '*.txt')):
		if path in noinline:
			continue
		parsed = parse_file(path)
		for script in parsed:
			scripts[script[0]] = script[2]
	for path in glob.iglob(os.path.join('src', 'common', 'scripted_triggers', '*.txt')):
		parsed = parse_file(path)
		for script in parsed:
			if len(script[2]) > 1 and type(script[2]) == type(list()) and not path.endswith( '00-triggers.txt' ):
				scripts[script[0]] = [['AND', '=', script[2]]]
			else:
				scripts[script[0]] = script[2]
	#highly cursed, johan smite me
	for path in glob.iglob(os.path.join('src', 'customizable_localization', '*.script')):
		parsed = parse_file(path)
		for script in parsed:
			scripts[script[0]] = script[2]

# Windows starts every worker process empty: hand it the parsed scripts instead of letting each one parse them again
def set_scripts(data):
	scripts.update(marshal.loads(data))

# The start data (00-POP_Init) is millions of short calls like _v={v=aac n=75.000}, hundreds to a line. Parsing them like
# other script takes longer than everything else together, so each call is put straight into the finished text of its
# script. Returns None if a line looks different: the file is then compiled like any other
initpath = os.path.join( 'src', 'events', '00-POP_Init' )
py_call = re.compile(r'(\w+)=\{(\w+)=([^\s{}=]+)(?: (\w+)=([^\s{}=]+))?\}\s*')
def compile_start_data(path):
	texts = dict()
	out = list()
	depth = 0

	def call(m):
		name, para1, value1, para2, value2 = m.groups()
		key = (name, para1, para2, depth)
		if key not in texts:
			paras = [[para1, '=', '\x01'], [para2, '=', '\x02']] if para2 else [[para1, '=', '\x01']]
			texts[key] = reconstruct(expand_script(name, paras, scripts, dict()), '\t' * depth)
		text = texts[key].replace('\x01', value1)
		return text.replace('\x02', value2) if para2 else text

	with open(path, encoding='ISO-8859-1') as f:
		for line in f:
			line = line.strip()
			if not line:
				continue
			if '#' in line or '"' in line:
				return None
			part = line.split(' = ')
			if len(part) == 2 and part[1] == '{':
				out.append('%s%s = { \n' % ('\t' * depth, part[0]))
				depth += 1
			elif len(part) == 2 and '{' not in line and '}' not in line:
				out.append('%s%s\n' % ('\t' * depth, line))
			else:
				close = line.count('}') - line.count('{')
				if close not in (0, 1) or (close and line[-1] != '}'):
					return None
				if line != '}':
					text, count = py_call.subn(call, line[:-1] if close else line)
					if count != line.count('{'):
						return None
					out.append(text)
				if close:
					depth -= 1
					out.append('%s}\n' % ('\t' * depth))
	return ''.join(out)

decisionpath = os.path.join( 'src', 'decisions' )
def compile_file(path, compress):
	if not scripts:
		load_scripts()
	text = None
	if path.startswith(initpath) and not compress:
		text = compile_start_data(path)
	if text is None:
		file = parse_file(path)
		if path.startswith(decisionpath):
			file = apply_script_to_decision(file, scripts, dict())
		else:
			file = apply_script(file, scripts, dict())
		text = reconstruct_compressed(file) if compress else reconstruct(file)
	if path.startswith( script_build_path + os.sep ):
		relpath = os.path.relpath( path, script_build_path )
	else:
		relpath = os.path.relpath( path, 'src' )
	buildpath = os.path.join( 'build', relpath )
	os.makedirs( os.path.dirname( buildpath ), exist_ok=True )
	with open(buildpath, 'w', encoding='ISO-8859-1') as f:
		f.write(text)

# helper functions since we can only pass one argument to multiprocess pool
def compile_and_save_uncompressed(path):
	compile_file(path, False)
def compile_and_save_compressed(path):
	compile_file(path, True)

def link_file ( filepath, destpath ):
	os.makedirs( os.path.dirname( destpath ), exist_ok=True )
	os.link( filepath, destpath )

def compile(compress=False, parse_init=True, debug=False):
	try:
		_compile(compress, parse_init, debug)
	except BaseException:
		print()
		sys.excepthook(*sys.exc_info())
		input('\nBuild FAILED, see the error above. Press Enter to exit...')
		sys.exit(1)

def _compile(compress=False, parse_init=True, debug=False):
	start = time.time()

	# files/paths to run through parsing
	parse = [
		'common',
		'customizable_localization',
		'decisions',
		'dlc_metadata',
		'events',
		'hints',
		'history',
		'localisation',
		'missions',
		'music'
	]

	# files/paths to link instead of parsing
	link = [
		[ 'common', 'graphicalculturetype.txt' ],
		[ 'common', 'ages' ],
		[ 'common', 'bookmarks' ],
		[ 'common', 'countries' ],
		[ 'common', 'country_colors' ],
		[ 'common', 'country_tags' ],
		[ 'common', 'cultures' ],
		[ 'common', 'event_modifiers' ],
		[ 'common', 'opinion_modifiers' ],
		[ 'common', 'province_names' ],
		[ 'common', 'scripted_triggers' ],
		[ 'common', 'scripted_effects' ],
		[ 'common', 'static_modifiers' ],
		[ 'common', 'tradenodes' ],
		[ 'common', 'units' ],
		[ 'customizable_localization', 'DISP-Trade_Bought.txt' ],
		[ 'customizable_localization', 'DISP-Trade_Bought_2.txt' ],
		[ 'customizable_localization', 'DISP-Trade_Bought_3.txt' ],
		[ 'customizable_localization', 'DISP-Trade_Sold.txt' ],
		[ 'customizable_localization', 'DISP-Trade_Sold_2.txt' ],
		[ 'customizable_localization', 'DISP-Trade_Sold_3.txt' ],
		[ 'events', 'SYS-CensusDisplay.txt' ],
		'gfx',
		[ 'history', 'countries' ],
		'interface',
		'map',
		'descriptor.mod',
		'thumbnail.png',
		'meiou.txt',
		'checksum_manifest.txt',
		'savefile_cleaner.py'
	]

	if not parse_init:
		link.extend([
			[ 'events', '00-POP_Init-0.txt' ],
			[ 'events', '00-POP_Init-1.txt' ],
			[ 'events', '00-POP_Init-2.txt' ]
		])

	ignore = [
		'gfx_unused'
	]

	parse = [ os.path.join( *p ) if type( p ) is list else p for p in parse ]
	link = [ os.path.join( *p ) if type( p ) is list else p for p in link ]

	def check_path_link ( path ):
		if path.split( os.sep )[0] in ignore:
			return False
		if os.path.join( 'src', path ) in noinline:
			return False
		for p in link:
			if path.startswith( p ):
				return True
		return False

	def check_path_parse ( path ):
		for p in parse:
			if path.startswith( p ):
				return not check_path_link( path )
		return False

	print( 'Clearing build directory...' )
	if ( os.path.exists( 'build' ) ):
		shutil.rmtree( 'build' )
	if os.path.exists( script_build_path ):
		shutil.rmtree( script_build_path )

	print( 'Running build scripts...' )
	for script in glob.glob( os.path.join( 'src', 'build_scripts', '*.py' ) ):
		runpy.run_path( script, { "outdir": script_build_path }, '__build__' )

	print( 'Reading file tree...' )

	parsepaths = []
	linkpaths = []

	files = glob.glob( os.path.join( 'src', '**' ), recursive=True )
	if not script_build_path.startswith( 'src' ):
		files += glob.glob( os.path.join( script_build_path, '**' ), recursive=True )
	for path in files:
		if os.path.isfile( path ):
			if path.startswith( os.path.join( script_build_path + os.sep ) ):
				relpath = os.path.relpath( path, script_build_path )
			else:
				relpath = os.path.relpath( path, 'src' )
			if check_path_parse( relpath ):
				if relpath.endswith( '.txt' ):
					parsepaths.append( path )
				else:
					linkpaths.append( path )
			elif check_path_link( relpath ):
				linkpaths.append( path )

	print( 'Loading scripts...' )
	load_scripts()
	pool_setup = {}
	if 'fork' in multiprocessing.get_all_start_methods():
		multiprocessing.set_start_method('fork')
	elif not debug:
		pool_setup = { 'initializer': set_scripts, 'initargs': (marshal.dumps(scripts),) }

	parsepaths.sort( key=os.path.getsize, reverse=True ) # the big files first, so that none is left over at the end
	file_count = len(parsepaths)
	print(f"Compiling {file_count} files...")
	if debug:
		print(f"DEBUG: Compiling sequentially (slower)")
	print(f'0% done', end='')
	if not debug:
		with multiprocessing.Pool( **pool_setup ) as pool:
			if compress:
				compiled_files_it = pool.imap_unordered(compile_and_save_compressed, parsepaths)
			else:
				compiled_files_it = pool.imap_unordered(compile_and_save_uncompressed, parsepaths)
			for i in range(file_count):
				next(compiled_files_it)
				if i % 60 == 59 or i + 1 == file_count:
					progress = 100*(i+1)/file_count
					sys.stdout.write('\x1b[2k') # clear line
					print(f'\r{progress:.1f}% done', end='')
	else:
		for i, f in enumerate(parsepaths):
			if compress:
				compile_and_save_compressed(f)
			else:
				compile_and_save_uncompressed(f)
			progress = 100*(i+1)/file_count
			sys.stdout.write('\x1b[2k') # clear line
			print(f'\r{progress:.1f}% done', end='')

	print("\nLinking static files...")
	for path in linkpaths:
		if path.startswith( script_build_path ):
			destpath = os.path.relpath( path, script_build_path )
		else:
			destpath = os.path.relpath( path, 'src' )
		destpath = os.path.join( 'build', destpath )
		link_file( path, destpath )

	order_texts.order_texts()

	end = time.time()
	print((end - start))
	input("\nBuild finished. Press Enter to exit...")

if __name__ == '__main__':
	compile()
