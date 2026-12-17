-- All functions operate on existing TEXT columns to retain historical JSON bytes.
CREATE FUNCTION account_key(v text) RETURNS text LANGUAGE sql IMMUTABLE AS $$
 SELECT casefold(btrim(COALESCE(v,'')) COLLATE "pg_unicode_fast") $$;
CREATE FUNCTION tracking_key(v text) RETURNS text LANGUAGE plpgsql IMMUTABLE AS $$
DECLARE original text; cleaned text;
BEGIN
 original := btrim(normalize(COALESCE(v,''), NFKC));
 cleaned := regexp_replace(original,'[[:space:]㐀-䶿一-鿿豈-﫿𠀀-𲎯]+','','g');
 RETURN casefold(COALESCE(NULLIF(cleaned,''),original) COLLATE "pg_unicode_fast");
END $$;
CREATE FUNCTION instr(haystack text, needle text) RETURNS integer LANGUAGE sql IMMUTABLE AS $$ SELECT strpos(haystack,needle) $$;
CREATE FUNCTION json_valid(v text) RETURNS boolean LANGUAGE plpgsql IMMUTABLE AS $$
BEGIN PERFORM v::jsonb; RETURN v IS NOT NULL; EXCEPTION WHEN invalid_text_representation THEN RETURN false; END $$;
CREATE FUNCTION json_extract(v text,p text) RETURNS text LANGUAGE plpgsql IMMUTABLE AS $$
DECLARE parts text[]; result jsonb;
BEGIN
 IF v IS NULL THEN RETURN NULL; END IF;
 -- Application paths contain object names (quoted when dynamic) and array indices.
 SELECT array_agg(COALESCE(m[1],m[2],m[3])) INTO parts
 FROM regexp_matches(p,'\."([^"]+)"|\.([^\.\[\]]+)|\[([0-9]+)\]','g') AS m;
 result:=v::jsonb #> COALESCE(parts,ARRAY[]::text[]);
 IF result='true'::jsonb THEN RETURN '1'; ELSIF result='false'::jsonb THEN RETURN '0'; END IF;
 RETURN result #>> '{}';
END $$;
CREATE FUNCTION json_array_length(v text) RETURNS integer LANGUAGE sql IMMUTABLE AS $$
 SELECT CASE WHEN jsonb_typeof(v::jsonb)='array' THEN jsonb_array_length(v::jsonb) ELSE 0 END $$;
CREATE FUNCTION json_each(v text) RETURNS TABLE(value text) LANGUAGE sql IMMUTABLE AS $$
 SELECT x::text FROM jsonb_array_elements(v::jsonb) x $$;
CREATE FUNCTION group_concat_step(state text, value text, delimiter text)
RETURNS text LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
 SELECT CASE WHEN value IS NULL THEN state WHEN state IS NULL THEN value
 ELSE state || COALESCE(delimiter,'') || value END $$;
CREATE AGGREGATE group_concat(text,text) (SFUNC=group_concat_step, STYPE=text);
CREATE FUNCTION json_remove(v text,p1 text,p2 text) RETURNS text LANGUAGE sql IMMUTABLE AS $$
 SELECT (v::jsonb - substring(p1 from 3) - substring(p2 from 3))::text $$;
-- Natural text ordering: GB18030 text segments, arbitrary-length numeric segments.
CREATE FUNCTION list_natural_key(v text) RETURNS bytea[] LANGUAGE plpgsql IMMUTABLE AS $$
DECLARE s text; token text; tokens text[]; last_numeric boolean:=false; result bytea[]:=ARRAY[]::bytea[];
BEGIN
 s:=btrim(regexp_replace(casefold(normalize(COALESCE(v,''),NFKC) COLLATE "pg_unicode_fast"),'[[:space:]]+',' ','g'));
 s:=translate(s,'٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹߀߁߂߃߄߅߆߇߈߉०१२३४५६७८९০১২৩৪৫৬৭৮৯੦੧੨੩੪੫੬੭੮੯૦૧૨૩૪૫૬૭૮૯୦୧୨୩୪୫୬୭୮୯௦௧௨௩௪௫௬௭௮௯౦౧౨౩౪౫౬౭౮౯೦೧೨೩೪೫೬೭೮೯൦൧൨൩൪൫൬൭൮൯෦෧෨෩෪෫෬෭෮෯๐๑๒๓๔๕๖๗๘๙໐໑໒໓໔໕໖໗໘໙༠༡༢༣༤༥༦༧༨༩၀၁၂၃၄၅၆၇၈၉႐႑႒႓႔႕႖႗႘႙០១២៣៤៥៦៧៨៩᠐᠑᠒᠓᠔᠕᠖᠗᠘᠙᥆᥇᥈᥉᥊᥋᥌᥍᥎᥏᧐᧑᧒᧓᧔᧕᧖᧗᧘᧙᪀᪁᪂᪃᪄᪅᪆᪇᪈᪉᪐᪑᪒᪓᪔᪕᪖᪗᪘᪙᭐᭑᭒᭓᭔᭕᭖᭗᭘᭙᮰᮱᮲᮳᮴᮵᮶᮷᮸᮹᱀᱁᱂᱃᱄᱅᱆᱇᱈᱉᱐᱑᱒᱓᱔᱕᱖᱗᱘᱙꘠꘡꘢꘣꘤꘥꘦꘧꘨꘩꣐꣑꣒꣓꣔꣕꣖꣗꣘꣙꤀꤁꤂꤃꤄꤅꤆꤇꤈꤉꧐꧑꧒꧓꧔꧕꧖꧗꧘꧙꧰꧱꧲꧳꧴꧵꧶꧷꧸꧹꩐꩑꩒꩓꩔꩕꩖꩗꩘꩙꯰꯱꯲꯳꯴꯵꯶꯷꯸꯹０１２３４５６７８９𐒠𐒡𐒢𐒣𐒤𐒥𐒦𐒧𐒨𐒩𐴰𐴱𐴲𐴳𐴴𐴵𐴶𐴷𐴸𐴹𑁦𑁧𑁨𑁩𑁪𑁫𑁬𑁭𑁮𑁯𑃰𑃱𑃲𑃳𑃴𑃵𑃶𑃷𑃸𑃹𑄶𑄷𑄸𑄹𑄺𑄻𑄼𑄽𑄾𑄿𑇐𑇑𑇒𑇓𑇔𑇕𑇖𑇗𑇘𑇙𑋰𑋱𑋲𑋳𑋴𑋵𑋶𑋷𑋸𑋹𑑐𑑑𑑒𑑓𑑔𑑕𑑖𑑗𑑘𑑙𑓐𑓑𑓒𑓓𑓔𑓕𑓖𑓗𑓘𑓙𑙐𑙑𑙒𑙓𑙔𑙕𑙖𑙗𑙘𑙙𑛀𑛁𑛂𑛃𑛄𑛅𑛆𑛇𑛈𑛉𑜰𑜱𑜲𑜳𑜴𑜵𑜶𑜷𑜸𑜹𑣠𑣡𑣢𑣣𑣤𑣥𑣦𑣧𑣨𑣩𑥐𑥑𑥒𑥓𑥔𑥕𑥖𑥗𑥘𑥙𑱐𑱑𑱒𑱓𑱔𑱕𑱖𑱗𑱘𑱙𑵐𑵑𑵒𑵓𑵔𑵕𑵖𑵗𑵘𑵙𑶠𑶡𑶢𑶣𑶤𑶥𑶦𑶧𑶨𑶩𑽐𑽑𑽒𑽓𑽔𑽕𑽖𑽗𑽘𑽙𖩠𖩡𖩢𖩣𖩤𖩥𖩦𖩧𖩨𖩩𖫀𖫁𖫂𖫃𖫄𖫅𖫆𖫇𖫈𖫉𖭐𖭑𖭒𖭓𖭔𖭕𖭖𖭗𖭘𖭙𝟎𝟏𝟐𝟑𝟒𝟓𝟔𝟕𝟖𝟗𝟘𝟙𝟚𝟛𝟜𝟝𝟞𝟟𝟠𝟡𝟢𝟣𝟤𝟥𝟦𝟧𝟨𝟩𝟪𝟫𝟬𝟭𝟮𝟯𝟰𝟱𝟲𝟳𝟴𝟵𝟶𝟷𝟸𝟹𝟺𝟻𝟼𝟽𝟾𝟿𞅀𞅁𞅂𞅃𞅄𞅅𞅆𞅇𞅈𞅉𞋰𞋱𞋲𞋳𞋴𞋵𞋶𞋷𞋸𞋹𞓰𞓱𞓲𞓳𞓴𞓵𞓶𞓷𞓸𞓹𞥐𞥑𞥒𞥓𞥔𞥕𞥖𞥗𞥘𞥙🯰🯱🯲🯳🯴🯵🯶🯷🯸🯹','0123456789012345678901234567890123456789012345678901234567890123456789012345678901234567890123456789012345678901234567890123456789012345678901234567890123456789012345678901234567890123456789012345678901234567890123456789012345678901234567890123456789012345678901234567890123456789012345678901234567890123456789012345678901234567890123456789012345678901234567890123456789012345678901234567890123456789012345678901234567890123456789012345678901234567890123456789012345678901234567890123456789012345678901234567890123456789012345678901234567890123456789012345678901234567890123456789012345678901234567890123456789012345678901234567890123456789012345678901234567890123456789');
 FOR tokens IN SELECT regexp_matches(s,'([0-9]+|[^0-9]+)','g') LOOP
   token:=tokens[1];
   IF token ~ '^[0-9]+$' THEN
     IF cardinality(result)=0 THEN result:=array_append(result,decode('00','hex')); END IF;
     last_numeric:=true;
     token:=COALESCE(NULLIF(ltrim(token,'0'),''),'0');
     result:=array_append(result,decode('01','hex')||int4send(length(token))||convert_to(token,'UTF8'));
   ELSE last_numeric:=false; result:=array_append(result,decode('00','hex')||convert_to(token,'GB18030')); END IF;
 END LOOP;
 IF last_numeric THEN result:=array_append(result,decode('00','hex')); END IF;
 RETURN result;
END $$;
