def entry($doc; $key): ($doc[0][$key] // null);
def tag: if type == "string" and test("^[a-z][a-z0-9_]{0,54}$") then . else "unavailable" end;
def score($doc): if (entry($doc; "score") | type) == "number" and
  (entry($doc; "score") as $score | [0,1,2,3] | index($score)) != null then entry($doc; "score") else "x" end;
(entry($cloud; "state") | tag) as $online |
(entry($local; "state") | tag) as $offline |
(($cloud[0].attempts // []) | length) as $count |
"research-router-v2.\($online).\($offline).\($count).\(score($cloud)).\(score($local))"
