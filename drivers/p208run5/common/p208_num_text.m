function s = p208_num_text(x)
% P2-08 run 5: the lossless text of one label number (design section 3.2); a formatting helper of the driver, not engine code. It replaces
% the short general format of run 4's driver in the sheet and in the notes. The engine's own file names come from p208_label_name.
%   finite x: the fewest significant decimal digits (1 to 17) that str2double reads back to the same 64 bits, in positional notation: no
%   exponent, no plus sign, no trailing zero after the point, no point for an integer value, a leading 0 before the point below 1, and a
%   minus sign whenever the sign bit is set (so -0 is -0). NaN is NaN; the infinities are Inf and -Inf.
if ~(isnumeric(x) && isreal(x) && isscalar(x))
    error('P208:numtext:input', 'p208_num_text takes one real number');
end
x = double(x);
if isnan(x)
    s = 'NaN';
    return
end
sgn = '';
if typecast(x, 'int64') < 0, sgn = '-'; end
a = abs(x);
if isinf(a)
    s = [sgn 'Inf'];
    return
end
if a == 0
    s = [sgn '0'];
    return
end
for nd = 1:17
    t = sprintf('%.*e', nd - 1, a);
    if typecast(str2double(t), 'uint64') == typecast(a, 'uint64'), break; end
end
p = strfind(t, 'e');
d = strrep(t(1:p - 1), '.', '');            % the digits; the point stands after the first one, times ten to the power ex
ex = str2double(t(p + 1:end));
d = regexprep(d, '0+$', '');                % the first digit is never 0, so d keeps at least one digit
if ex < 0
    s = [sgn '0.' repmat('0', 1, -ex - 1) d];
elseif numel(d) <= ex + 1
    s = [sgn d repmat('0', 1, ex + 1 - numel(d))];
else
    s = [sgn d(1:ex + 1) '.' d(ex + 2:end)];
end
end
