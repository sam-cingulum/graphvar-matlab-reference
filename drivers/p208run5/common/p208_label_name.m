function s = p208_label_name(x)
% P208_LABEL_NAME  The engine's group-file name text for one numeric label x (a real double scalar).
%   Sources: P2-08 v0.4.5 section 4.2 B9 "Engine (v0.4.4; R19 extended by R59, R60, R63; DEVIATIONS 77)", section 9.1
%   "Numeric labels (R63, R65)", R59, R60, R63, R65; DEVIATIONS rows 74, 76 and 77.
%   The shortest decimal digits that read back to the same double, in plain positional notation (no exponent), with '-' for a
%   negative and no '.0' on an integer. -0 and 0 are one label, written '0' (R63). No refusal for non-integer, negative or large
%   labels (R59). NaN and Inf are not ruled: they raise the harness-only error P208:name:unruled.
if ~(isnumeric(x) && isreal(x) && isscalar(x))
    error('P208:name:notNumeric', 'p208_label_name takes one real numeric scalar');
end
x = double(x);
if isnan(x) || isinf(x)
    error('P208:name:unruled', 'p208_label_name: no engine rule for the label %s', num2str(x));
end
if x == 0
    s = '0';
    return
end
a = abs(x);
for k = 1:17
    e = sprintf('%.*e', k - 1, a);
    if str2double(e) == a
        break
    end
end
ie = find(e == 'e', 1);
mant = e(1:ie - 1);
ex = str2double(e(ie + 1:end));
d = mant(mant ~= '.');
if ex >= 0
    if numel(d) <= ex + 1
        ip = [d repmat('0', 1, ex + 1 - numel(d))];
        fp = '';
    else
        ip = d(1:ex + 1);
        fp = d(ex + 2:end);
    end
else
    ip = '0';
    fp = [repmat('0', 1, -ex - 1) d];
end
while ~isempty(fp) && fp(end) == '0'
    fp(end) = [];
end
if isempty(fp)
    s = ip;
else
    s = [ip '.' fp];
end
if x < 0
    s = ['-' s];
end
end
