function d = uigetdir(varargin)
% P2-08 battery (part hz only): recording stub for MATLAB's uigetdir. It returns the next result folder the job made, in the order the
% job made them (P208.dirs); nothing is computed.
global P208
d = P208.dirs{1};
P208.dirs(1) = [];
P208.dlg{end+1} = struct('fn', 'uigetdir', 'title', '', 'text', d, 'buttons', {{}}, 'answer', d);
end
