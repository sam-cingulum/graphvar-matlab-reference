function uiwait(varargin)
% P2-08 battery: GraphVar waits for the message box to be closed; with the message box replaced by a stub there is nothing to wait for.
global P208
P208.dlg{end+1} = struct('fn', 'uiwait', 'title', '', 'text', '', 'buttons', {{}}, 'answer', '');
end
