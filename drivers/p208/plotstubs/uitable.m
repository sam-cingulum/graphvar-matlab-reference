function varargout = uitable(varargin)
% P2-08 battery: display only. GraphVar's permutation test and its Plot_HZ window draw a figure; with no display the call is replaced by
% nothing. It has no effect on any number.
varargout = cell(1, nargout);
if nargout > 0, varargout{1} = 1; end
end
