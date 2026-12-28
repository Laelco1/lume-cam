-- Add from Tools > Scripts. Nothing changes until the button is pressed.
local obs = obslua

function script_description()
    return "Cria uma cena vertical com fonte de navegador local. Configure a tela do OBS em 1080 × 1920 a 30 fps. Cenas existentes são preservadas."
end

local function create_scene(safari)
    local title = safari and "Lume Safari - Reels" or "Lume USB - Reels"
    local source_name = title .. " (vídeo)"
    for _, name in ipairs({title, source_name}) do
        local existing = obs.obs_get_source_by_name(name)
        if existing ~= nil then
            obs.obs_source_release(existing)
            obs.script_log(obs.LOG_WARNING, "Nome já em uso. Nenhuma alteração feita.")
            return false
        end
    end
    local settings = obs.obs_data_create()
    local route = safari and "/obs" or "/preview"
    obs.obs_data_set_string(settings, "url", "http://127.0.0.1:8841" .. route)
    obs.obs_data_set_int(settings, "width", 1080)
    obs.obs_data_set_int(settings, "height", 1920)
    obs.obs_data_set_bool(settings, "fps_custom", true)
    obs.obs_data_set_int(settings, "fps", 30)
    local source = obs.obs_source_create("browser_source", source_name, settings, nil)
    obs.obs_data_release(settings)
    if source == nil then
        obs.script_log(obs.LOG_ERROR, "Verifique se a fonte Navegador está instalada.")
        return false
    end
    local scene = obs.obs_scene_create(title)
    if scene ~= nil then
        obs.obs_scene_add(scene, source)
        obs.obs_scene_release(scene)
    end
    obs.obs_source_release(source)
    return false
end

function script_properties()
    local props = obs.obs_properties_create()
    obs.obs_properties_add_button(props, "native", "Criar cena USB ou Wi-Fi", function() return create_scene(false) end)
    obs.obs_properties_add_button(props, "safari", "Criar cena Safari", function() return create_scene(true) end)
    return props
end
