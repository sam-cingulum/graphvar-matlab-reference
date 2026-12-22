function v = g4_threshold(texts, type)
% G4 battery (P2-12 section 5, R6 to R10; line 10): checks the threshold texts of a run and returns their numbers.
% Written only from P1-01 section 3 (the grammar and the three checks) and rulings 132 and 134, not from any toolbox file.
% texts is a cell of texts, type is proportional, absolute, significance or none.
% Only spaces and tabs are taken off at the ends. Any other character stays, in the test and in the message.
% A text is tested for the grammar, then for the range. The specs do not say in which order several texts of one list are tested; no
% registered case depends on it. The same holds for type none with a text that is not a number.
% The range is tested on str2double's number. The kit compares these numbers with the exact ones outside MATLAB.
v = zeros(1, numel(texts));
for k = 1:numel(texts)
    s = texts{k};
    at = find(s ~= ' ' & s ~= char(9));
    if isempty(at)
        s = '';
    else
        s = s(at(1):at(end));
    end
    if ~isNumber(s)
        stop('Threshold ''%s'' is not a number', s);
    end
    v(k) = str2double(s);
    switch type
        case 'proportional'
            ok = v(k) > 0 && v(k) <= 1;
            range = '0 < p <= 1';
        case 'absolute'
            ok = isfinite(v(k));
            range = 'any finite value';
        case 'significance'
            ok = v(k) >= 0 && v(k) <= 1;
            range = '0 <= alpha <= 1';
        case 'none'
            stop('Threshold type none takes no threshold values');
        otherwise
            error('g4:threshold:type', 'g4_threshold: no type named %s', type);
    end
    if ~ok
        stop('Threshold %s is out of range for %s thresholds (allowed: %s)', s, type, range);
    end
end
end

function stop(fmt, varargin)
error('GV:construct:threshold', '%s', sprintf(fmt, varargin{:}));
end

function yes = isNumber(s)
% [sign] digits [. [digits]] [exponent]  or  [sign] . digits [exponent], over the whole text
m = regexp(s, '^[+-]?([0-9]+(\.[0-9]*)?|\.[0-9]+)([eE][+-]?[0-9]+)?', 'match', 'once');
yes = ~isempty(s) && strcmp(m, s);
end
