function varargout = multiWaitbar(varargin)
% G3 battery (P2-10 section 1.2, row "Progress window"; P2-11 section 3.6 item 5). Follows the spec wording only. GraphVar's progress window
% (a figure) is replaced by a function that draws nothing and touches no number. First on the path, in front of drivers/p210/stubs. Item 5
% asks for the ordered lastwarn (identifier, text) after each item evaluation, with lastwarn cleared before it. The driver cannot call
% between two items inside CalcVars, so this stub is the one place it runs between them: the job's progress object calls multiWaitbar on
% every start and cycle (P2-10 section 1.2). At every call it reads lastwarn, appends one entry (the call's number, its first argument when
% that is text, identifier, text) to P210.warn when a warning is set, and clears lastwarn. The scorer places each entry among the item
% evaluations by the call number and the wrapper log. Nothing else is done.
global P210
if isstruct(P210) && isfield(P210, 'warn')
    P210.nwb = P210.nwb + 1;
    [msg, id] = lastwarn;
    if ~isempty(msg) || ~isempty(id)
        label = '';
        if ~isempty(varargin) && ischar(varargin{1}), label = varargin{1}; end
        P210.warn{end + 1} = struct('call', P210.nwb, 'label', label, 'id', id, 'text', msg);
        lastwarn('');
    end
end
varargout = cell(1, nargout);
end
