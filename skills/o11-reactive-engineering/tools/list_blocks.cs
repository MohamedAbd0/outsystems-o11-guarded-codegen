eSpace => {
    var own = eSpace.MobileFlows.SelectMany(flow => flow.Nodes.OfType<OutSystems.Model.UI.Mobile.IMobileBlock>()
        .Select(block => flow.Name + "/" + block.Name + "(" + string.Join(", ", block.InputParameters.Select(input => input.Name)) + ")"
            + (block.Events.Any() ? " raises " + string.Join(", ", block.Events.Select(raised => raised.Name)) : ""))).ToList();
    var shared = eSpace.References.SelectMany(module => module.MobileFlows.SelectMany(flow => flow.Nodes
        .OfType<OutSystems.Model.UI.Mobile.IMobileBlockSignature>().Select(block => module.Name + "/" + flow.Name + "/" + block.Name))).ToList();
    throw new Exception("BLOCKS in this module (" + own.Count + "): " + string.Join("; ", own)
        + " | BLOCKS from references (" + shared.Count + "): " + string.Join("; ", shared));
}